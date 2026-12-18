import base64
import ipaddress
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509
from pydantic import ValidationError

from app.core.config import BASE_DIR, get_settings
from app.core.constants import BrokerSetup, DeviceMessaging, EnvironmentSetup, Heartbeat
from app.core.heartbeat import beat, heartbeat_path, is_alive
from app.deployment.broker import BrokerSettings, prepare_broker, render_bridge
from app.deployment.environment import build_environment, parse_key
from app.simulation.device import reading_series

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
TEMPLATE = (
    "PUBLIC_HOST=localhost\n"
    "\n"
    "JWT_SECRET=CHANGE_ME\n"
    "FIELD_ENCRYPTION_KEY=CHANGE_ME\n"
    "POSTGRES_PASSWORD=CHANGE_ME\n"
    "MQTT_BRIDGE_CLIENT_ID=likolens-bridge-CHANGE_ME\n"
)


def values(content: str) -> dict[str, str]:
    result = {}
    for line in content.splitlines():
        if key := parse_key(line):
            result[key] = line.partition("=")[2]
    return result


def server_certificate(directory: Path) -> x509.Certificate:
    return x509.load_pem_x509_certificate((directory / BrokerSetup.SERVER_CERT).read_bytes())


def alternative_names(certificate: x509.Certificate) -> x509.SubjectAlternativeName:
    return certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value


class TestEnvironment:
    def test_new_file_gets_every_secret_generated(self) -> None:
        update = build_environment(TEMPLATE, None)
        result = values(update.content)
        assert EnvironmentSetup.PLACEHOLDER not in update.content
        assert set(update.generated) == {
            "JWT_SECRET",
            "FIELD_ENCRYPTION_KEY",
            "POSTGRES_PASSWORD",
            "MQTT_BRIDGE_CLIENT_ID",
        }
        assert re.fullmatch(r"[0-9a-f]{64}", result["JWT_SECRET"])
        assert len(base64.b64decode(result["FIELD_ENCRYPTION_KEY"])) == EnvironmentSetup.SECRET_BYTES
        assert re.fullmatch(BrokerSetup.CLIENT_ID_PATTERN, result["MQTT_BRIDGE_CLIENT_ID"])
        assert result["MQTT_BRIDGE_CLIENT_ID"].startswith("likolens-bridge-")
        assert result["PUBLIC_HOST"] == "localhost"

    def test_secrets_differ_between_runs(self) -> None:
        first = values(build_environment(TEMPLATE, None).content)
        second = values(build_environment(TEMPLATE, None).content)
        assert first["POSTGRES_PASSWORD"] != second["POSTGRES_PASSWORD"]

    def test_existing_values_are_kept_and_missing_keys_appended(self) -> None:
        current = "# local\nPUBLIC_HOST=likolens.example.org\nJWT_SECRET=kept-secret\n"
        update = build_environment(TEMPLATE, current, lambda key: f"new-{key}")
        result = values(update.content)
        assert update.content.startswith("# local\n")
        assert result["PUBLIC_HOST"] == "likolens.example.org"
        assert result["JWT_SECRET"] == "kept-secret"
        assert result["POSTGRES_PASSWORD"] == "new-POSTGRES_PASSWORD"
        assert update.added == ("FIELD_ENCRYPTION_KEY", "POSTGRES_PASSWORD", "MQTT_BRIDGE_CLIENT_ID")
        assert EnvironmentSetup.APPENDED_HEADER in update.content

    def test_placeholder_left_in_existing_file_is_replaced(self) -> None:
        current = TEMPLATE.replace("JWT_SECRET=CHANGE_ME", "JWT_SECRET=done")
        update = build_environment(TEMPLATE, current, lambda key: "generated")
        assert update.added == ()
        assert "JWT_SECRET" not in update.generated
        assert values(update.content)["POSTGRES_PASSWORD"] == "generated"

    def test_complete_file_is_not_changed(self) -> None:
        current = build_environment(TEMPLATE, None).content
        update = build_environment(TEMPLATE, current)
        assert not update.changed
        assert update.content == current

    def test_comments_and_blank_lines_are_not_keys(self) -> None:
        assert parse_key("# JWT_SECRET=CHANGE_ME") is None
        assert parse_key("   ") is None
        assert parse_key("NO_ASSIGNMENT") is None
        assert parse_key(" KEY = value") == "KEY"

    def test_example_file_lists_every_deployment_secret(self) -> None:
        example = (BASE_DIR / ".env.example").read_text(encoding="utf-8")
        update = build_environment(example, None, lambda key: "x")
        assert {"POSTGRES_PASSWORD", "JWT_SECRET", "FIELD_ENCRYPTION_KEY", "MQTT_GATEWAY_PASSWORD"} <= set(
            update.generated
        )


class TestBrokerCertificates:
    def test_first_run_issues_authority_and_server_certificate(self, tmp_path: Path) -> None:
        report = prepare_broker(tmp_path / "certs", tmp_path / "conf", BrokerSettings(), NOW)
        assert report.authority_issued
        assert report.server_issued
        authority = x509.load_pem_x509_certificate(
            (tmp_path / "certs" / BrokerSetup.AUTHORITY_CERT).read_bytes()
        )
        server = server_certificate(tmp_path / "certs")
        server.verify_directly_issued_by(authority)
        constraints = server.extensions.get_extension_for_class(x509.BasicConstraints).value
        assert not constraints.ca

    def test_server_certificate_names_public_and_internal_hosts(self, tmp_path: Path) -> None:
        settings = BrokerSettings(public_host="likolens.example.org")
        prepare_broker(tmp_path, tmp_path / "conf", settings, NOW)
        names = alternative_names(server_certificate(tmp_path))
        assert set(names.get_values_for_type(x509.DNSName)) == {
            "likolens.example.org",
            "mosquitto",
            "localhost",
        }
        assert ipaddress.ip_address("127.0.0.1") in names.get_values_for_type(x509.IPAddress)

    def test_address_as_public_host_becomes_ip_name(self, tmp_path: Path) -> None:
        prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(public_host="192.168.1.20"), NOW)
        names = alternative_names(server_certificate(tmp_path))
        assert ipaddress.ip_address("192.168.1.20") in names.get_values_for_type(x509.IPAddress)
        assert "192.168.1.20" not in names.get_values_for_type(x509.DNSName)

    def test_second_run_keeps_valid_certificates(self, tmp_path: Path) -> None:
        prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(), NOW)
        before = server_certificate(tmp_path).serial_number
        report = prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(), NOW + timedelta(days=1))
        assert not report.authority_issued
        assert not report.server_issued
        assert server_certificate(tmp_path).serial_number == before

    def test_new_public_host_reissues_only_server_certificate(self, tmp_path: Path) -> None:
        prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(), NOW)
        report = prepare_broker(
            tmp_path, tmp_path / "conf", BrokerSettings(public_host="lab.likolens.app"), NOW
        )
        assert not report.authority_issued
        assert report.server_issued

    def test_certificate_close_to_expiry_is_renewed(self, tmp_path: Path) -> None:
        prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(), NOW)
        late = NOW + BrokerSetup.SERVER_VALIDITY - BrokerSetup.RENEW_BEFORE + timedelta(hours=1)
        report = prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(), late)
        assert report.server_issued
        assert not report.authority_issued

    def test_replaced_authority_forces_new_server_certificate(self, tmp_path: Path) -> None:
        prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(), NOW)
        (tmp_path / BrokerSetup.AUTHORITY_KEY).unlink()
        report = prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(mqtt_bridge_host=""), NOW)
        assert report.authority_issued
        assert report.server_issued

    @pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
    def test_private_keys_are_readable_by_owner_only(self, tmp_path: Path) -> None:
        prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(), NOW)
        for name in (BrokerSetup.AUTHORITY_KEY, BrokerSetup.SERVER_KEY):
            assert (tmp_path / name).stat().st_mode & 0o777 == BrokerSetup.PRIVATE_KEY_MODE


class TestBridge:
    def test_bridge_forwards_device_topics_only(self) -> None:
        config = render_bridge(
            BrokerSettings(mqtt_bridge_host="broker.emqx.io", mqtt_bridge_client_id="likolens-bridge-1a2b")
        )
        assert config is not None
        lines = config.splitlines()
        assert "address broker.emqx.io:8883" in lines
        assert "remote_clientid likolens-bridge-1a2b" in lines
        assert "bridge_insecure false" in lines
        assert f"topic {DeviceMessaging.TOPIC_ROOT}/+/telemetry in 1" in lines
        assert f"topic {DeviceMessaging.TOPIC_ROOT}/+/status in 1" in lines
        assert f"topic {DeviceMessaging.TOPIC_ROOT}/+/config out 1" in lines
        assert not any(line.endswith("both 1") or "#" in line for line in lines)

    def test_empty_host_disables_bridge_and_removes_old_file(self, tmp_path: Path) -> None:
        enabled = BrokerSettings(mqtt_bridge_host="broker.emqx.io")
        assert prepare_broker(tmp_path, tmp_path / "conf", enabled, NOW).bridge_enabled
        assert (tmp_path / "conf" / BrokerSetup.BRIDGE_CONFIG).is_file()
        report = prepare_broker(tmp_path, tmp_path / "conf", BrokerSettings(mqtt_bridge_host=""), NOW)
        assert not report.bridge_enabled
        assert not (tmp_path / "conf" / BrokerSetup.BRIDGE_CONFIG).exists()

    def test_blank_host_from_environment_file_disables_bridge(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MQTT_BRIDGE_HOST", "")
        assert render_bridge(BrokerSettings()) is None

    @pytest.mark.parametrize(
        "host", ["broker.emqx.io\nconnection evil", "broker emqx", "-broker.io", "broker.io/path"]
    )
    def test_host_that_could_inject_configuration_is_rejected(self, host: str) -> None:
        with pytest.raises(ValidationError):
            BrokerSettings(mqtt_bridge_host=host)

    def test_client_id_must_be_plain(self) -> None:
        with pytest.raises(ValidationError):
            BrokerSettings(mqtt_bridge_client_id="bridge id\naddress x")


class TestDeploymentFiles:
    def test_image_tag_matches_application_version(self) -> None:
        version = get_settings().app_version
        compose = (BASE_DIR / "docker-compose.yml").read_text(encoding="utf-8")
        assert f"image: likolens-api:{version}" in compose
        for script in ("deploy.ps1", "deploy.sh"):
            assert f"likolens-api:{version}" in (BASE_DIR / "deploy" / script).read_text(encoding="utf-8")

    def test_gateway_user_matches_broker_acl(self) -> None:
        compose = (BASE_DIR / "docker-compose.yml").read_text(encoding="utf-8")
        user = re.search(r"MQTT_USERNAME: &gateway-user (\S+)", compose)
        assert user is not None
        acl = (BASE_DIR / "deploy" / "mosquitto" / "acl").read_text(encoding="utf-8")
        assert f"user {user.group(1)}" in acl.splitlines()

    def test_devices_may_only_use_their_own_topics(self) -> None:
        acl = (BASE_DIR / "deploy" / "mosquitto" / "acl").read_text(encoding="utf-8").splitlines()
        patterns = [line for line in acl if line.startswith("pattern ")]
        assert patterns
        assert all(f"{DeviceMessaging.TOPIC_ROOT}/%c/" in line for line in patterns)


def test_reading_series_ends_now_with_even_steps() -> None:
    readings = reading_series([5.0, 6.0, 7.0], NOW, timedelta(minutes=1), humidity=45)
    assert [reading.measured_at for reading in readings] == [
        NOW - timedelta(minutes=2),
        NOW - timedelta(minutes=1),
        NOW,
    ]
    assert all(reading.humidity == 45 for reading in readings)


class TestHeartbeat:
    def test_fresh_heartbeat_is_alive(self, tmp_path: Path) -> None:
        path = heartbeat_path(tmp_path, Heartbeat.GATEWAY)
        beat(path)
        assert is_alive(path, datetime.now(UTC), Heartbeat.MAX_AGE)

    def test_stale_heartbeat_is_dead(self, tmp_path: Path) -> None:
        path = heartbeat_path(tmp_path, Heartbeat.WORKER)
        beat(path)
        later = datetime.now(UTC) + Heartbeat.MAX_AGE + timedelta(seconds=1)
        assert not is_alive(path, later, Heartbeat.MAX_AGE)

    def test_missing_heartbeat_is_dead(self, tmp_path: Path) -> None:
        assert not is_alive(heartbeat_path(tmp_path, Heartbeat.WORKER), datetime.now(UTC), Heartbeat.MAX_AGE)
