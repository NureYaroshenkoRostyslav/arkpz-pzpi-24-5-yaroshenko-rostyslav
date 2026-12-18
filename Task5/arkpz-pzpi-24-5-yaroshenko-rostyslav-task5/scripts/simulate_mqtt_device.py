import argparse
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import BASE_DIR
from app.core.constants import DeploymentCheck, DeviceMessaging
from app.simulation.device import BrokerEndpoint, SimulatedDevice, reading_series

OUT_DIR = BASE_DIR.joinpath(*DeploymentCheck.OUT_DIR)
DEFAULT_CA = OUT_DIR / DeploymentCheck.MQTT_CA


class DeviceSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env", OUT_DIR / DeploymentCheck.DEMO_DEVICE_ENV),
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    public_host: str = DeploymentCheck.DEFAULT_HOST
    mqtts_port: int = Field(DeploymentCheck.DEFAULT_MQTTS_PORT, ge=1, le=65535)
    device_serial: str | None = None
    device_token: str | None = None


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send signed one-minute readings ending now over MQTT")
    parser.add_argument("temperatures", nargs="+", type=float)
    parser.add_argument("--serial", help="defaults to DEVICE_SERIAL")
    parser.add_argument("--token", help="defaults to DEVICE_TOKEN")
    parser.add_argument("--humidity", type=float)
    parser.add_argument("--battery", type=int)
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--ca", type=Path, help="CA of the broker; the system store is used for other hosts")
    parser.add_argument("--step-minutes", type=float, default=1.0)
    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()
    settings = DeviceSettings()
    serial = arguments.serial or settings.device_serial
    token = arguments.token or settings.device_token
    if not serial or not token:
        raise SystemExit("Pass --serial and --token or set DEVICE_SERIAL and DEVICE_TOKEN")
    host = arguments.host or settings.public_host
    ca_file = arguments.ca
    if ca_file is None and host == settings.public_host and DEFAULT_CA.is_file():
        ca_file = DEFAULT_CA
    endpoint = BrokerEndpoint(host, arguments.port or settings.mqtts_port, ca_file)
    readings = reading_series(
        arguments.temperatures,
        datetime.now(UTC),
        timedelta(minutes=arguments.step_minutes),
        arguments.humidity,
    )
    with SimulatedDevice(serial, token, endpoint) as device:
        device.send_telemetry(readings, arguments.battery)
        print(f"Sent {len(readings)} readings from {serial} to {endpoint.host}:{endpoint.port}")
        config = device.wait_reply(DeviceMessaging.PUBLISH_TIMEOUT_S)
    if config is None:
        raise SystemExit("No configuration reply: check the device serial, token and gateway logs")
    print(f"Configuration from server: {config.model_dump_json()}")


if __name__ == "__main__":
    main()
