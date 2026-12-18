import uuid
from datetime import datetime, timedelta

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import AuditAction, CertificateRules
from app.core.enums import CertificateKind, NotificationKind
from app.core.exceptions import ConflictError, DomainValidationError, NotFoundError
from app.core.localization import format_moment
from app.models import Certificate, Device, User
from app.repositories.base import PageResult
from app.repositories.devices import DeviceRepository
from app.repositories.system import CertificateRepository
from app.repositories.users import UserRepository
from app.schemas.admin import CertificateIssue, CertificateRead, IssuedCertificate
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.notifications import NotificationPublisher


class CertificateService(BaseService):
    def __init__(self, session: Session, audit: AuditService) -> None:
        super().__init__(session)
        self._certificates = CertificateRepository(session)
        self._devices = DeviceRepository(session)
        self._audit = audit

    def search(
        self, kind: CertificateKind | None, active_only: bool, limit: int, offset: int
    ) -> PageResult[Certificate]:
        return self._certificates.search(kind, utc_now() if active_only else None, limit, offset)

    def issue(self, admin: User, data: CertificateIssue, ip_address: str | None) -> IssuedCertificate:
        device = self._get_device(data.device_id) if data.device_id else None
        common_name = device.serial_number if device else data.host_name
        if common_name is None:
            raise DomainValidationError("certificate_subject_required")
        now = utc_now()
        authority = self._get_or_create_authority(now)
        kind = CertificateKind.DEVICE if device else CertificateKind.SERVER
        not_after = min(now + timedelta(days=data.valid_days), authority.not_after)
        certificate, private_key = _sign_leaf(authority, kind, common_name, now, not_after)
        if device is not None:
            self._certificates.revoke_for_device(device.id, now)
        entity = self._certificates.add(_to_entity(certificate, kind, common_name, device))
        self._audit.record(
            AuditAction.CERTIFICATE_ISSUE,
            "certificate",
            entity.id,
            admin.id,
            ip_address,
            {"kind": kind.value, "common_name": common_name},
        )
        self._commit()
        return IssuedCertificate(
            certificate=CertificateRead.model_validate(entity),
            certificate_pem=entity.certificate_pem,
            private_key_pem=_private_key_to_pem(private_key),
            authority_pem=authority.certificate_pem,
        )

    def revoke(self, admin: User, certificate_id: uuid.UUID, ip_address: str | None) -> Certificate:
        certificate = self._certificates.get(certificate_id)
        if certificate is None:
            raise NotFoundError("certificate")
        if certificate.kind is CertificateKind.AUTHORITY:
            raise ConflictError("authority_not_revocable")
        if certificate.revoked_at is None:
            certificate.revoked_at = utc_now()
            self._audit.record(
                AuditAction.CERTIFICATE_REVOKE, "certificate", certificate.id, admin.id, ip_address
            )
            self._commit()
        return certificate

    def revocation_list(self) -> str:
        now = utc_now()
        authority = self._get_or_create_authority(now)
        builder = (
            x509.CertificateRevocationListBuilder()
            .issuer_name(_load_certificate(authority).subject)
            .last_update(now)
            .next_update(now + timedelta(days=CertificateRules.REVOCATION_LIST_DAYS))
        )
        for certificate in self._certificates.list_revoked(now):
            builder = builder.add_revoked_certificate(
                x509.RevokedCertificateBuilder()
                .serial_number(int(certificate.serial_number, 16))
                .revocation_date(certificate.revoked_at or now)
                .build()
            )
        signed = builder.sign(_load_private_key(authority), hashes.SHA256())
        self._commit()
        return signed.public_bytes(serialization.Encoding.PEM).decode()

    @staticmethod
    def notify_expiring(session: Session, publisher: NotificationPublisher, now: datetime) -> int:
        deadline = now + timedelta(days=CertificateRules.EXPIRY_NOTICE_DAYS)
        admins = UserRepository(session).list_active_admins()
        return sum(
            publisher.publish(
                admin,
                NotificationKind.CERTIFICATE_EXPIRING,
                str(certificate.id),
                name=certificate.common_name,
                moment=format_moment(certificate.not_after, admin.timezone),
            )
            for certificate in CertificateRepository(session).list_expiring(now, deadline)
            for admin in admins
        )

    def _get_device(self, device_id: uuid.UUID) -> Device:
        device = self._devices.get(device_id)
        if device is None:
            raise NotFoundError("device")
        return device

    def _get_or_create_authority(self, now: datetime) -> Certificate:
        self._certificates.lock_authority_creation()
        authority = self._certificates.get_authority(now)
        if authority is None:
            authority = self._certificates.add(_create_authority(now))
        return authority


def _create_authority(now: datetime) -> Certificate:
    private_key = ec.generate_private_key(ec.SECP256R1())
    name = _subject(CertificateRules.AUTHORITY_NAME)
    certificate = (
        _builder(name, name, private_key, now, now + timedelta(days=CertificateRules.AUTHORITY_DAYS))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(_key_usage(is_authority=True), critical=True)
        .sign(private_key, hashes.SHA256())
    )
    entity = _to_entity(certificate, CertificateKind.AUTHORITY, CertificateRules.AUTHORITY_NAME, None)
    entity.private_key_pem = _private_key_to_pem(private_key)
    return entity


def _sign_leaf(
    authority: Certificate, kind: CertificateKind, common_name: str, now: datetime, not_after: datetime
) -> tuple[x509.Certificate, ec.EllipticCurvePrivateKey]:
    issuer = _load_certificate(authority)
    private_key = ec.generate_private_key(ec.SECP256R1())
    is_server = kind is CertificateKind.SERVER
    usage = ExtendedKeyUsageOID.SERVER_AUTH if is_server else ExtendedKeyUsageOID.CLIENT_AUTH
    builder = (
        _builder(_subject(common_name), issuer.subject, private_key, now, not_after)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(_key_usage(is_authority=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([usage]), critical=False)
    )
    if is_server:
        builder = builder.add_extension(
            x509.SubjectAlternativeName([x509.DNSName(common_name)]), critical=False
        )
    return builder.sign(_load_private_key(authority), hashes.SHA256()), private_key


def _builder(
    subject: x509.Name,
    issuer: x509.Name,
    private_key: ec.EllipticCurvePrivateKey,
    not_before: datetime,
    not_after: datetime,
) -> x509.CertificateBuilder:
    return (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
    )


def _key_usage(is_authority: bool) -> x509.KeyUsage:
    return x509.KeyUsage(
        digital_signature=not is_authority,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=is_authority,
        crl_sign=is_authority,
        encipher_only=False,
        decipher_only=False,
    )


def _subject(common_name: str) -> x509.Name:
    return x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, CertificateRules.ORGANIZATION),
            x509.NameAttribute(NameOID.COMMON_NAME, common_name),
        ]
    )


def _to_entity(
    certificate: x509.Certificate, kind: CertificateKind, common_name: str, device: Device | None
) -> Certificate:
    return Certificate(
        kind=kind,
        common_name=common_name,
        device_id=None if device is None else device.id,
        serial_number=f"{certificate.serial_number:x}",
        fingerprint=certificate.fingerprint(hashes.SHA256()).hex(),
        certificate_pem=certificate.public_bytes(serialization.Encoding.PEM).decode(),
        not_before=certificate.not_valid_before_utc,
        not_after=certificate.not_valid_after_utc,
    )


def _load_certificate(entity: Certificate) -> x509.Certificate:
    return x509.load_pem_x509_certificate(entity.certificate_pem.encode())


def _load_private_key(entity: Certificate) -> ec.EllipticCurvePrivateKey:
    if entity.private_key_pem is None:
        raise ConflictError("authority_key_missing")
    key = serialization.load_pem_private_key(entity.private_key_pem.encode(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise ConflictError("authority_key_missing")
    return key


def _private_key_to_pem(private_key: ec.EllipticCurvePrivateKey) -> str:
    return private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
