import queue
import ssl
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.reasoncodes import ReasonCode
from pydantic import ValidationError

from app.core.constants import DeviceMessaging
from app.core.security import hash_token
from app.domain.device_messages import seal, signing_key, topic_for, unseal, verify
from app.schemas.devices import (
    DeviceConfigMessage,
    DeviceStatusMessage,
    DeviceTelemetryMessage,
    TelemetryReading,
)


@dataclass(frozen=True, slots=True)
class BrokerEndpoint:
    host: str
    port: int
    ca_file: Path | None
    tls: bool = True


def new_client(endpoint: BrokerEndpoint, client_id: str) -> mqtt.Client:
    client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2, client_id=client_id)
    if endpoint.tls:
        ca_file = str(endpoint.ca_file) if endpoint.ca_file else None
        client.tls_set(ca_certs=ca_file, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    return client


def reading_series(
    temperatures: list[float], end: datetime, step: timedelta, humidity: float | None = None
) -> list[TelemetryReading]:
    count = len(temperatures)
    return [
        TelemetryReading(
            measured_at=end - step * (count - index - 1),
            temperature_c=Decimal(str(value)),
            humidity=Decimal(str(humidity)) if humidity is not None else None,
        )
        for index, value in enumerate(temperatures)
    ]


class SimulatedDevice:
    def __init__(self, serial_number: str, device_token: str, endpoint: BrokerEndpoint) -> None:
        self._serial = serial_number
        self._key = signing_key(hash_token(device_token))
        self._endpoint = endpoint
        self._replies: queue.Queue[DeviceConfigMessage] = queue.Queue()
        self._ready: queue.Queue[ReasonCode] = queue.Queue()
        self._client = new_client(endpoint, serial_number)
        self._client.on_connect = self._on_connect
        self._client.on_subscribe = self._on_subscribe
        self._client.on_message = self._on_message

    def __enter__(self) -> "SimulatedDevice":
        self.connect()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def connect(self) -> None:
        self._client.connect(self._endpoint.host, self._endpoint.port, DeviceMessaging.KEEPALIVE_S)
        self._client.loop_start()
        try:
            reason = self._ready.get(timeout=DeviceMessaging.PUBLISH_TIMEOUT_S)
        except queue.Empty as error:
            self.close()
            raise TimeoutError("MQTT broker did not answer the connection") from error
        if reason.is_failure:
            self.close()
            raise ConnectionError(f"MQTT broker refused the device: {reason}")

    def close(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()

    def send_telemetry(
        self, readings: list[TelemetryReading], battery_level: int | None = None, firmware: str | None = None
    ) -> None:
        sent_at = int(datetime.now(UTC).timestamp())
        message = DeviceTelemetryMessage(
            readings=readings, battery_level=battery_level, firmware_version=firmware, sent_at=sent_at
        )
        self._publish(DeviceMessaging.TELEMETRY, message.model_dump_json(exclude_none=True))

    def send_status(self, status: DeviceStatusMessage) -> None:
        self._publish(DeviceMessaging.STATUS, status.model_dump_json(exclude_none=True))

    def wait_reply(self, timeout_s: float) -> DeviceConfigMessage | None:
        try:
            return self._replies.get(timeout=timeout_s)
        except queue.Empty:
            return None

    def _publish(self, kind: str, body: str) -> None:
        topic = topic_for(self._serial, kind)
        info = self._client.publish(topic, seal(self._key, topic, body), qos=DeviceMessaging.QOS)
        info.wait_for_publish(DeviceMessaging.PUBLISH_TIMEOUT_S)
        if not info.is_published():
            raise TimeoutError(f"MQTT broker did not acknowledge {kind}")

    def _on_connect(
        self, client: mqtt.Client, userdata: Any, flags: Any, reason: ReasonCode, properties: Any
    ) -> None:
        if reason.is_failure:
            self._ready.put(reason)
            return
        client.subscribe(topic_for(self._serial, DeviceMessaging.CONFIG), DeviceMessaging.QOS)

    def _on_subscribe(
        self, client: mqtt.Client, userdata: Any, mid: int, reasons: list[ReasonCode], properties: Any
    ) -> None:
        self._ready.put(reasons[0])

    def _on_message(self, client: mqtt.Client, userdata: Any, message: mqtt.MQTTMessage) -> None:
        if message.retain:
            return
        try:
            sealed = unseal(bytes(message.payload).decode("utf-8"))
        except UnicodeDecodeError:
            return
        if sealed is None or not verify(self._key, message.topic, sealed):
            return
        try:
            self._replies.put(DeviceConfigMessage.model_validate_json(sealed.body))
        except ValidationError:
            return


def count_deliveries(endpoint: BrokerEndpoint, client_id: str, topic: str, wait_s: float) -> int:
    subscribed: queue.Queue[ReasonCode] = queue.Queue()
    delivered: queue.Queue[str] = queue.Queue()
    client = new_client(endpoint, client_id)

    def on_connect(
        client: mqtt.Client, userdata: Any, flags: Any, reason: ReasonCode, properties: Any
    ) -> None:
        if reason.is_failure:
            subscribed.put(reason)
            return
        client.subscribe(topic, DeviceMessaging.QOS)

    def on_subscribe(
        client: mqtt.Client, userdata: Any, mid: int, reasons: list[ReasonCode], properties: Any
    ) -> None:
        subscribed.put(reasons[0])

    def on_message(client: mqtt.Client, userdata: Any, message: mqtt.MQTTMessage) -> None:
        delivered.put(message.topic)

    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.connect(endpoint.host, endpoint.port, DeviceMessaging.KEEPALIVE_S)
    client.loop_start()
    try:
        reason = subscribed.get(timeout=DeviceMessaging.PUBLISH_TIMEOUT_S)
        if reason.is_failure:
            return 0
        stop = threading.Event()
        stop.wait(wait_s)
        return delivered.qsize()
    except queue.Empty as error:
        raise TimeoutError("MQTT broker did not answer the subscription") from error
    finally:
        client.disconnect()
        client.loop_stop()
