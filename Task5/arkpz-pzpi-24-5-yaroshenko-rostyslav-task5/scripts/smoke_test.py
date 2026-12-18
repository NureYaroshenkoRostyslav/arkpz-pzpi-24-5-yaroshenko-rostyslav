import argparse
import secrets
import ssl
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import BASE_DIR
from app.core.constants import DeploymentCheck, DeviceMessaging
from app.core.enums import LocationKind
from app.domain.device_messages import topic_for
from app.simulation.device import BrokerEndpoint, SimulatedDevice, count_deliveries, reading_series

OUT_DIR = BASE_DIR.joinpath(*DeploymentCheck.OUT_DIR)
API = DeploymentCheck.API_PREFIX


class SmokeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8-sig", extra="ignore"
    )

    public_host: str = DeploymentCheck.DEFAULT_HOST
    http_port: int = Field(DeploymentCheck.DEFAULT_HTTP_PORT, ge=1, le=65535)
    https_port: int = Field(DeploymentCheck.DEFAULT_HTTPS_PORT, ge=1, le=65535)
    mqtts_port: int = Field(DeploymentCheck.DEFAULT_MQTTS_PORT, ge=1, le=65535)
    seed_admin_email: str
    seed_admin_password: SecretStr


class SmokeCheckError(Exception):
    pass


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeCheckError(message)


def expect_status(response: httpx2.Response, status: int) -> None:
    expect(
        response.status_code == status,
        f"{response.request.method} {response.request.url.path} returned {response.status_code}: "
        f"{response.text[:200]}",
    )


def payload(response: httpx2.Response, status: int) -> Any:
    expect_status(response, status)
    return response.json()


class SmokeTest:
    def __init__(self, settings: SmokeSettings, https_ca: Path, mqtt_ca: Path) -> None:
        self._settings = settings
        port = "" if settings.https_port == DeploymentCheck.DEFAULT_HTTPS_PORT else f":{settings.https_port}"
        self._base_url = f"https://{settings.public_host}{port}"
        self._http = httpx2.Client(
            base_url=self._base_url,
            verify=ssl.create_default_context(cafile=str(https_ca) if https_ca.is_file() else None),
            timeout=DeploymentCheck.HTTP_TIMEOUT_S,
        )
        self._broker = BrokerEndpoint(settings.public_host, settings.mqtts_port, mqtt_ca)
        suffix = secrets.token_hex(DeploymentCheck.SUFFIX_BYTES)
        self._email = f"smoke-{suffix}@{DeploymentCheck.EMAIL_DOMAIN}"
        self._password = secrets.token_urlsafe(DeploymentCheck.SUFFIX_BYTES * 3)
        self._serial = f"SMOKE-{suffix.upper()}"
        self._user_headers: dict[str, str] = {}
        self._device: dict[str, Any] = {}

    def steps(self) -> list[tuple[str, Callable[[], str]]]:
        return [
            ("HTTPS and database health", self.health),
            ("HTTP redirects to HTTPS", self.redirect),
            ("Security headers", self.headers),
            ("Interactive API documentation", self.documentation),
            ("Administration API", self.administration),
            ("User registration and login", self.account),
            ("Storage location and IoT device", self.device),
            ("Signed telemetry over MQTT TLS", self.telemetry),
            ("Telemetry stored by the server", self.stored),
            ("Broker denies foreign topics", self.broker_acl),
        ]

    def health(self) -> str:
        body = payload(self._http.get("/health"), 200)
        expect(body.get("status") == "ok", f"health status is {body}")
        return f"version {body.get('version')}"

    def redirect(self) -> str:
        port = (
            ""
            if self._settings.http_port == DeploymentCheck.DEFAULT_HTTP_PORT
            else f":{self._settings.http_port}"
        )
        response = httpx2.get(
            f"http://{self._settings.public_host}{port}/health", timeout=DeploymentCheck.HTTP_TIMEOUT_S
        )
        location = response.headers.get("location", "")
        expect(
            response.status_code in DeploymentCheck.REDIRECT_STATUSES, f"HTTP answered {response.status_code}"
        )
        expect(location.startswith("https://"), f"redirect goes to {location}")
        return location

    def headers(self) -> str:
        response = self._http.get("/health")
        missing = [name for name in DeploymentCheck.REQUIRED_HEADERS if name not in response.headers]
        expect(not missing, f"missing headers: {', '.join(missing)}")
        expect(DeploymentCheck.HIDDEN_HEADER not in response.headers, "Server header is exposed")
        return ", ".join(DeploymentCheck.REQUIRED_HEADERS)

    def documentation(self) -> str:
        expect_status(self._http.get("/docs"), 200)
        schema = payload(self._http.get("/openapi.json"), 200)
        return f"{len(schema['paths'])} paths"

    def administration(self) -> str:
        headers = self._login(
            self._settings.seed_admin_email, self._settings.seed_admin_password.get_secret_value()
        )
        statistics = payload(self._http.get(f"{API}/admin/statistics", headers=headers), 200)
        jobs = payload(self._http.get(f"{API}/admin/jobs", headers=headers), 200)
        return f"{len(statistics)} statistics groups, {len(jobs)} background jobs"

    def account(self) -> str:
        payload(
            self._http.post(
                f"{API}/auth/register",
                json={"email": self._email, "password": self._password, "full_name": "Smoke Test"},
            ),
            201,
        )
        self._user_headers = self._login(self._email, self._password)
        return self._email

    def device(self) -> str:
        location = payload(
            self._http.post(
                f"{API}/locations",
                json={"name": "Smoke fridge", "kind": LocationKind.FRIDGE.value},
                headers=self._user_headers,
            ),
            201,
        )
        self._device = payload(
            self._http.post(
                f"{API}/devices",
                json={"serial_number": self._serial, "name": "Smoke module", "location_id": location["id"]},
                headers=self._user_headers,
            ),
            201,
        )
        return self._serial

    def telemetry(self) -> str:
        readings = reading_series(
            list(DeploymentCheck.TEMPERATURES), datetime.now(UTC), DeploymentCheck.READING_STEP
        )
        with SimulatedDevice(self._serial, self._device["device_token"], self._broker) as device:
            device.send_telemetry(readings)
            config = device.wait_reply(DeviceMessaging.PUBLISH_TIMEOUT_S)
        if config is None:
            raise SmokeCheckError("no signed configuration came back from the server")
        return f"config: interval {config.measure_interval_s} s"

    def stored(self) -> str:
        device_id = self._device["device"]["id"]
        rows = payload(
            self._http.get(f"{API}/devices/{device_id}/telemetry", headers=self._user_headers), 200
        )
        expect(len(rows) == len(DeploymentCheck.TEMPERATURES), f"server stored {len(rows)} readings")
        return f"{len(rows)} readings"

    def broker_acl(self) -> str:
        foreign = topic_for("+", DeviceMessaging.CONFIG)
        delivered = count_deliveries(
            self._broker, f"{self._serial}-probe", foreign, DeploymentCheck.ACL_PROBE_WAIT_S
        )
        expect(delivered == 0, f"anonymous client received {delivered} messages from {foreign}")
        return f"no foreign configurations delivered from {foreign}"

    def cleanup(self) -> None:
        if self._user_headers:
            self._http.post(
                f"{API}/users/me/delete", json={"password": self._password}, headers=self._user_headers
            )
        self._http.close()

    def _login(self, email: str, password: str) -> dict[str, str]:
        tokens = payload(
            self._http.post(f"{API}/auth/login", json={"email": email, "password": password}), 200
        )
        return {"Authorization": f"Bearer {tokens['access_token']}"}


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="End-to-end check of a deployed LikoLens system")
    parser.add_argument("--https-ca", type=Path, default=OUT_DIR / DeploymentCheck.HTTPS_ROOT)
    parser.add_argument("--mqtt-ca", type=Path, default=OUT_DIR / DeploymentCheck.MQTT_CA)
    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()
    smoke = SmokeTest(SmokeSettings(), arguments.https_ca, arguments.mqtt_ca)
    failures = 0
    try:
        for name, step in smoke.steps():
            try:
                detail = step()
            except (SmokeCheckError, OSError, ValueError, httpx2.HTTPError) as error:
                failures += 1
                print(f"FAIL  {name}: {error}")
                break
            print(f"OK    {name}: {detail}")
    finally:
        smoke.cleanup()
    if failures:
        sys.exit(1)
    print("Deployment check passed")


if __name__ == "__main__":
    main()
