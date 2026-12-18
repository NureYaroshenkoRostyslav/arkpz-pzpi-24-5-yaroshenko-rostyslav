import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.constants import DeviceMessaging
from app.core.enums import DeviceStatus
from app.domain.device_messages import (
    MessageKind,
    parse_topic,
    seal,
    signing_key,
    topic_for,
    unseal,
    verify,
)
from app.models import Device
from app.repositories.devices import DeviceRepository
from app.schemas.devices import DeviceConfig, DeviceConfigMessage, DeviceStatusMessage, DeviceTelemetryMessage
from app.services.devices import TelemetryService

logger = logging.getLogger(__name__)


class DeviceMessageError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class OutgoingMessage:
    topic: str
    payload: str


class ConfigPublisher(Protocol):
    def publish(self, message: OutgoingMessage) -> None: ...


class NullConfigPublisher:
    def publish(self, message: OutgoingMessage) -> None:
        return None


def config_message(device: Device, config: DeviceConfig, now: datetime) -> OutgoingMessage:
    body = DeviceConfigMessage(
        issued_at=int(now.timestamp()),
        measure_interval_s=config.measure_interval_s,
        temperature_min_c=float(config.temperature_min_c) if config.temperature_min_c is not None else None,
        temperature_max_c=float(config.temperature_max_c) if config.temperature_max_c is not None else None,
        humidity_max=float(config.humidity_max) if config.humidity_max is not None else None,
    ).model_dump_json()
    topic = topic_for(device.serial_number, DeviceMessaging.CONFIG)
    return OutgoingMessage(topic, seal(signing_key(device.token_hash), topic, body))


def config_retraction(serial_number: str) -> OutgoingMessage:
    return OutgoingMessage(topic_for(serial_number, DeviceMessaging.CONFIG), "")


class DeviceMessageService:
    def __init__(self, session: Session, telemetry: TelemetryService) -> None:
        self._devices = DeviceRepository(session)
        self._telemetry = telemetry

    def handle(self, topic: str, payload: bytes, now: datetime) -> OutgoingMessage | None:
        destination = parse_topic(topic)
        if destination is None:
            raise DeviceMessageError("unknown_topic")
        if len(payload) > DeviceMessaging.PAYLOAD_MAX_BYTES:
            raise DeviceMessageError("message_too_large")
        device = self._devices.get_by_serial(destination.serial_number)
        if device is None:
            raise DeviceMessageError("unknown_device")
        try:
            sealed = unseal(payload.decode("utf-8"))
        except UnicodeDecodeError as error:
            raise DeviceMessageError("malformed_message") from error
        if sealed is None or not verify(signing_key(device.token_hash), topic, sealed):
            raise DeviceMessageError("invalid_signature")
        if device.status is not DeviceStatus.ACTIVE or not device.owner.is_active:
            raise DeviceMessageError("device_inactive")
        if destination.kind is MessageKind.TELEMETRY:
            telemetry = self._parse(DeviceTelemetryMessage, sealed.body)
            self._ensure_fresh(telemetry.sent_at, now)
            result = self._telemetry.ingest(device, telemetry)
            logger.info(
                "Device %s: %s readings accepted, %s duplicates",
                device.serial_number,
                result.accepted,
                result.duplicates,
            )
            return config_message(device, result.config, now)
        status = self._parse(DeviceStatusMessage, sealed.body)
        self._ensure_fresh(status.sent_at, now)
        self._telemetry.record_status(device, status)
        logger.info(
            "Device %s status: alarm=%s buffered=%s", device.serial_number, status.alarm, status.buffered
        )
        return None

    @staticmethod
    def _parse[Message: BaseModel](model: type[Message], body: str) -> Message:
        try:
            return model.model_validate_json(body)
        except ValidationError as error:
            raise DeviceMessageError("malformed_message") from error

    @staticmethod
    def _ensure_fresh(sent_at: int, now: datetime) -> None:
        if abs(now.timestamp() - sent_at) > DeviceMessaging.MAX_CLOCK_SKEW.total_seconds():
            raise DeviceMessageError("stale_message")


class DeviceConfigDistributor:
    def __init__(self, telemetry: TelemetryService, publisher: ConfigPublisher) -> None:
        self._telemetry = telemetry
        self._publisher = publisher

    def message_for(self, device: Device, now: datetime) -> OutgoingMessage:
        return config_message(device, self._telemetry.device_config(device), now)

    def retract(self, serial_numbers: list[str]) -> None:
        for serial_number in serial_numbers:
            self.deliver(config_retraction(serial_number))

    def deliver(self, message: OutgoingMessage) -> None:
        try:
            self._publisher.publish(message)
        except (OSError, RuntimeError, ValueError):
            logger.warning("Configuration for %s was not delivered", message.topic, exc_info=True)
