import ipaddress
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.constants import BrokerSetup, DeviceMessaging
from app.domain.device_messages import topic_for

Address = ipaddress.IPv4Address | ipaddress.IPv6Address


class BrokerSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    public_host: str = Field(BrokerSetup.DEFAULT_PUBLIC_HOST, pattern=BrokerSetup.HOST_PATTERN)
    mqtt_bridge_host: str | None = Field(None, pattern=BrokerSetup.HOST_PATTERN)
    mqtt_bridge_port: int = Field(BrokerSetup.DEFAULT_BRIDGE_PORT, ge=1, le=65535)
    mqtt_bridge_client_id: str = Field(
        BrokerSetup.DEFAULT_BRIDGE_CLIENT_ID, pattern=BrokerSetup.CLIENT_ID_PATTERN
    )

    @field_validator("mqtt_bridge_host", mode="before")
    @classmethod
    def _blank_host_disables_bridge(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


@dataclass(frozen=True, slots=True)
class ServerNames:
    hosts: tuple[str, ...]
    addresses: tuple[Address, ...]

    @classmethod
    def for_public_host(cls, public_host: str) -> "ServerNames":
        hosts = list(BrokerSetup.INTERNAL_HOSTS)
        addresses = [ipaddress.ip_address(value) for value in BrokerSetup.INTERNAL_ADDRESSES]
        try:
            address = ipaddress.ip_address(public_host)
        except ValueError:
            if public_host not in hosts:
                hosts.insert(0, public_host)
        else:
            if address not in addresses:
                addresses.insert(0, address)
        return cls(tuple(hosts), tuple(addresses))

    def alternative_names(self) -> list[x509.GeneralName]:
        return [
            *(x509.DNSName(host) for host in self.hosts),
            *(x509.IPAddress(address) for address in self.addresses),
        ]


@dataclass(frozen=True, slots=True)
class Authority:
    certificate: x509.Certificate
    key: ec.EllipticCurvePrivateKey


@dataclass(frozen=True, slots=True)
class BrokerReport:
    authority_issued: bool
    server_issued: bool
    bridge_enabled: bool


def _write(path: Path, data: bytes, mode: int) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def _name(common_name: str) -> x509.Name:
    return x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, BrokerSetup.ORGANIZATION),
            x509.NameAttribute(NameOID.COMMON_NAME, common_name),
        ]
    )


def _key_bytes(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )


def _is_current(certificate: x509.Certificate, now: datetime) -> bool:
    return (
        certificate.not_valid_before_utc <= now
        and certificate.not_valid_after_utc - BrokerSetup.RENEW_BEFORE > now
    )


def _load_authority(directory: Path, now: datetime) -> Authority | None:
    cert_path = directory / BrokerSetup.AUTHORITY_CERT
    key_path = directory / BrokerSetup.AUTHORITY_KEY
    if not cert_path.is_file() or not key_path.is_file():
        return None
    certificate = x509.load_pem_x509_certificate(cert_path.read_bytes())
    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not _is_current(certificate, now):
        return None
    if certificate.public_key() != key.public_key():
        return None
    return Authority(certificate, key)


def _issue_authority(directory: Path, now: datetime) -> Authority:
    key = ec.generate_private_key(ec.SECP256R1())
    name = _name(BrokerSetup.AUTHORITY_NAME)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + BrokerSetup.AUTHORITY_VALIDITY)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    _write(directory / BrokerSetup.AUTHORITY_KEY, _key_bytes(key), BrokerSetup.PRIVATE_KEY_MODE)
    _write(
        directory / BrokerSetup.AUTHORITY_CERT,
        certificate.public_bytes(serialization.Encoding.PEM),
        BrokerSetup.PUBLIC_FILE_MODE,
    )
    return Authority(certificate, key)


def _server_is_valid(directory: Path, authority: Authority, names: ServerNames, now: datetime) -> bool:
    cert_path = directory / BrokerSetup.SERVER_CERT
    if not cert_path.is_file() or not (directory / BrokerSetup.SERVER_KEY).is_file():
        return False
    certificate = x509.load_pem_x509_certificate(cert_path.read_bytes())
    if certificate.issuer != authority.certificate.subject or not _is_current(certificate, now):
        return False
    try:
        certificate.verify_directly_issued_by(authority.certificate)
    except (InvalidSignature, ValueError, TypeError):
        return False
    try:
        present = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return False
    return set(names.hosts) <= set(present.get_values_for_type(x509.DNSName)) and set(names.addresses) <= set(
        present.get_values_for_type(x509.IPAddress)
    )


def _issue_server(directory: Path, authority: Authority, names: ServerNames, now: datetime) -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    certificate = (
        x509.CertificateBuilder()
        .subject_name(_name(names.hosts[0]))
        .issuer_name(authority.certificate.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + BrokerSetup.SERVER_VALIDITY)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName(names.alternative_names()), critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(authority.key.public_key()), critical=False
        )
        .sign(authority.key, hashes.SHA256())
    )
    _write(directory / BrokerSetup.SERVER_KEY, _key_bytes(key), BrokerSetup.PRIVATE_KEY_MODE)
    _write(
        directory / BrokerSetup.SERVER_CERT,
        certificate.public_bytes(serialization.Encoding.PEM),
        BrokerSetup.PUBLIC_FILE_MODE,
    )


def render_bridge(settings: BrokerSettings) -> str | None:
    if not settings.mqtt_bridge_host:
        return None
    inbound = [f"topic {topic_for('+', kind)} in {DeviceMessaging.QOS}" for kind in BrokerSetup.INBOUND_KINDS]
    outbound = [
        f"topic {topic_for('+', kind)} out {DeviceMessaging.QOS}" for kind in BrokerSetup.OUTBOUND_KINDS
    ]
    lines = [
        f"connection {BrokerSetup.BRIDGE_NAME}",
        f"address {settings.mqtt_bridge_host}:{settings.mqtt_bridge_port}",
        f"remote_clientid {settings.mqtt_bridge_client_id}",
        f"bridge_protocol_version {BrokerSetup.BRIDGE_PROTOCOL}",
        f"bridge_cafile {BrokerSetup.SYSTEM_CA_BUNDLE}",
        "bridge_insecure false",
        "cleansession true",
        "try_private false",
        "notifications false",
        *inbound,
        *outbound,
    ]
    return "\n".join(lines) + "\n"


def prepare_broker(
    certificate_dir: Path, config_dir: Path, settings: BrokerSettings, now: datetime
) -> BrokerReport:
    certificate_dir.mkdir(parents=True, exist_ok=True)
    config_dir.mkdir(parents=True, exist_ok=True)

    authority = _load_authority(certificate_dir, now)
    authority_issued = authority is None
    if authority is None:
        authority = _issue_authority(certificate_dir, now)

    names = ServerNames.for_public_host(settings.public_host)
    server_issued = not _server_is_valid(certificate_dir, authority, names, now)
    if server_issued:
        _issue_server(certificate_dir, authority, names, now)

    bridge_path = config_dir / BrokerSetup.BRIDGE_CONFIG
    bridge = render_bridge(settings)
    if bridge is None:
        bridge_path.unlink(missing_ok=True)
    else:
        _write(bridge_path, bridge.encode("utf-8"), BrokerSetup.PUBLIC_FILE_MODE)
    return BrokerReport(authority_issued, server_issued, bridge is not None)
