import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_config_publisher
from app.core.security import hash_token
from app.domain.device_messages import (
    MessageKind,
    SealedMessage,
    parse_topic,
    seal,
    sign,
    signing_key,
    topic_for,
    unseal,
    verify,
)
from app.mqtt_gateway import build_message_service
from app.services.device_gateway import DeviceMessageError, OutgoingMessage
from tests.conftest import API, DEFAULT_PASSWORD

SERIAL = "LL-1"
TELEMETRY_TOPIC = topic_for(SERIAL, MessageKind.TELEMETRY)
STATUS_TOPIC = topic_for(SERIAL, MessageKind.STATUS)


class RecordingPublisher:
    def __init__(self) -> None:
        self.messages: list[OutgoingMessage] = []

    def publish(self, message: OutgoingMessage) -> None:
        self.messages.append(message)


class UnreachableBroker:
    def publish(self, message: OutgoingMessage) -> None:
        raise ConnectionRefusedError(message.topic)


@pytest.fixture
def device_token(client: TestClient, user_headers: dict[str, str]) -> str:
    location = client.post(
        f"{API}/locations", headers=user_headers, json={"name": "Холодильник", "kind": "fridge"}
    ).json()
    response = client.post(
        f"{API}/devices",
        headers=user_headers,
        json={"serial_number": SERIAL, "name": "Модуль", "location_id": location["id"]},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["device_token"])


@pytest.fixture
def handle(
    session_factory: sessionmaker[Session],
) -> Callable[[str, bytes, datetime], OutgoingMessage | None]:
    def run(topic: str, payload: bytes, now: datetime) -> OutgoingMessage | None:
        with session_factory() as session:
            return build_message_service(session).handle(topic, payload, now)

    return run


def _key(token: str) -> bytes:
    return signing_key(hash_token(token))


def _telemetry_body(now: datetime, temperatures: list[float]) -> str:
    readings = [
        {
            "measured_at": (now - timedelta(minutes=len(temperatures) - index)).isoformat(),
            "temperature_c": value,
            "humidity": 50,
            "light_lux": 120,
        }
        for index, value in enumerate(temperatures)
    ]
    message = {"sent_at": int(now.timestamp()), "battery_level": 64, "firmware_version": "1.0.0"}
    return json.dumps({**message, "readings": readings})


def test_signature_matches_firmware_vector() -> None:
    key = signing_key(hash_token("device-token"))

    signature = sign(key, "likolens/v1/devices/LL-1/config", '{"a":1}')

    assert signature == "b0e0e1fcf5ca15f6d802604ea42a797902335a8c558e1c5adcf5c43c4238b22f"


def test_seal_and_unseal_round_trip() -> None:
    key = signing_key(hash_token("secret"))
    payload = seal(key, TELEMETRY_TOPIC, '{"x":"a\\nb"}')

    message = unseal(payload)

    assert message is not None
    assert message.body == '{"x":"a\\nb"}'
    assert verify(key, TELEMETRY_TOPIC, message)
    assert not verify(key, STATUS_TOPIC, message)
    assert not verify(key, TELEMETRY_TOPIC, SealedMessage('{"x":1}', message.signature))


@pytest.mark.parametrize("payload", ["", "{}", '{"a":1}\nabc', "no-separator" * 8])
def test_unseal_rejects_malformed_payloads(payload: str) -> None:
    assert unseal(payload) is None


@pytest.mark.parametrize(
    ("topic", "expected"),
    [
        ("likolens/v1/devices/LL-1/telemetry", (SERIAL, MessageKind.TELEMETRY)),
        ("likolens/v1/devices/LL-1/status", (SERIAL, MessageKind.STATUS)),
        ("likolens/v1/devices/LL-1/config", None),
        ("likolens/v1/devices//telemetry", None),
        ("likolens/v1/devices/LL-1/telemetry/extra", None),
        ("other/LL-1/telemetry", None),
    ],
)
def test_parse_topic(topic: str, expected: tuple[str, MessageKind] | None) -> None:
    parsed = parse_topic(topic)

    assert (None if parsed is None else (parsed.serial_number, parsed.kind)) == expected


def test_signed_telemetry_is_stored_and_answered_with_signed_config(
    client: TestClient,
    user_headers: dict[str, str],
    device_token: str,
    handle: Callable[[str, bytes, datetime], OutgoingMessage | None],
) -> None:
    now = datetime.now(UTC)
    key = _key(device_token)
    payload = seal(key, TELEMETRY_TOPIC, _telemetry_body(now, [4.5, 5.0, 5.5])).encode()

    reply = handle(TELEMETRY_TOPIC, payload, now)
    repeated = handle(TELEMETRY_TOPIC, payload, now)

    assert reply is not None
    assert repeated is not None
    assert reply.topic == topic_for(SERIAL, "config")
    sealed = unseal(reply.payload)
    assert sealed is not None
    assert verify(key, reply.topic, sealed)
    config = json.loads(sealed.body)
    assert config["measure_interval_s"] == 60
    assert config["issued_at"] == int(now.timestamp())
    devices = client.get(f"{API}/devices", headers=user_headers).json()["items"]
    assert devices[0]["battery_level"] == 64
    assert devices[0]["firmware_version"] == "1.0.0"


def test_status_message_updates_device_without_reply(
    client: TestClient,
    user_headers: dict[str, str],
    device_token: str,
    handle: Callable[[str, bytes, datetime], OutgoingMessage | None],
) -> None:
    now = datetime.now(UTC)
    body = json.dumps(
        {
            "sent_at": int(now.timestamp()),
            "firmware_version": "1.0.1",
            "battery_level": 12,
            "rssi_dbm": -61,
            "uptime_s": 3600,
            "buffered": 0,
            "alarm": "none",
            "mkt_24h_c": 5.2,
        }
    )

    reply = handle(STATUS_TOPIC, seal(_key(device_token), STATUS_TOPIC, body).encode(), now)

    device = client.get(f"{API}/devices", headers=user_headers).json()["items"][0]
    assert reply is None
    assert device["battery_level"] == 12
    assert device["firmware_version"] == "1.0.1"


def _sealed_for(topic: str) -> Callable[[bytes, str], str]:
    return lambda key, body: seal(key, topic, body)


@pytest.mark.parametrize(
    ("topic", "payload_for", "reason"),
    [
        ("likolens/v1/devices/LL-1/config", _sealed_for(TELEMETRY_TOPIC), "unknown_topic"),
        ("likolens/v1/devices/LL-404/telemetry", _sealed_for(TELEMETRY_TOPIC), "unknown_device"),
        (TELEMETRY_TOPIC, lambda _, body: seal(b"wrong-key", TELEMETRY_TOPIC, body), "invalid_signature"),
        (TELEMETRY_TOPIC, _sealed_for(STATUS_TOPIC), "invalid_signature"),
        (TELEMETRY_TOPIC, lambda _, body: body, "invalid_signature"),
        (TELEMETRY_TOPIC, lambda key, _: seal(key, TELEMETRY_TOPIC, '{"readings":[]}'), "malformed_message"),
    ],
)
def test_untrusted_messages_are_rejected(
    device_token: str,
    handle: Callable[[str, bytes, datetime], OutgoingMessage | None],
    topic: str,
    payload_for: Callable[[bytes, str], str],
    reason: str,
) -> None:
    now = datetime.now(UTC)
    payload = payload_for(_key(device_token), _telemetry_body(now, [5.0])).encode()

    with pytest.raises(DeviceMessageError) as error:
        handle(topic, payload, now)

    assert error.value.reason == reason


def test_replayed_message_outside_clock_window_is_rejected(
    device_token: str, handle: Callable[[str, bytes, datetime], OutgoingMessage | None]
) -> None:
    sent = datetime.now(UTC) - timedelta(minutes=10)
    payload = seal(_key(device_token), TELEMETRY_TOPIC, _telemetry_body(sent, [5.0])).encode()

    with pytest.raises(DeviceMessageError) as error:
        handle(TELEMETRY_TOPIC, payload, datetime.now(UTC))

    assert error.value.reason == "stale_message"


def test_inactive_device_messages_are_rejected(
    client: TestClient,
    user_headers: dict[str, str],
    device_token: str,
    handle: Callable[[str, bytes, datetime], OutgoingMessage | None],
) -> None:
    device_id = client.get(f"{API}/devices", headers=user_headers).json()["items"][0]["id"]
    client.patch(f"{API}/devices/{device_id}", headers=user_headers, json={"status": "inactive"})
    now = datetime.now(UTC)
    payload = seal(_key(device_token), TELEMETRY_TOPIC, _telemetry_body(now, [5.0])).encode()

    with pytest.raises(DeviceMessageError) as error:
        handle(TELEMETRY_TOPIC, payload, now)

    assert error.value.reason == "device_inactive"


def test_device_update_pushes_signed_config(
    client: TestClient, user_headers: dict[str, str], device_token: str
) -> None:
    publisher = RecordingPublisher()
    cast(FastAPI, client.app).dependency_overrides[get_config_publisher] = lambda: publisher
    device_id = client.get(f"{API}/devices", headers=user_headers).json()["items"][0]["id"]

    response = client.patch(
        f"{API}/devices/{device_id}", headers=user_headers, json={"measure_interval_s": 120}
    )

    assert response.status_code == 200, response.text
    assert len(publisher.messages) == 1
    message = publisher.messages[0]
    sealed = unseal(message.payload)
    assert message.topic == topic_for(SERIAL, "config")
    assert sealed is not None
    assert verify(_key(device_token), message.topic, sealed)
    assert json.loads(sealed.body)["measure_interval_s"] == 120


def test_device_update_succeeds_when_broker_is_unreachable(
    client: TestClient, user_headers: dict[str, str], device_token: str
) -> None:
    cast(FastAPI, client.app).dependency_overrides[get_config_publisher] = UnreachableBroker
    device_id = client.get(f"{API}/devices", headers=user_headers).json()["items"][0]["id"]

    response = client.patch(f"{API}/devices/{device_id}", headers=user_headers, json={"name": "Кухня"})

    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Кухня"


def test_deleted_device_config_is_cleared_from_broker(
    client: TestClient, user_headers: dict[str, str], device_token: str
) -> None:
    publisher = RecordingPublisher()
    cast(FastAPI, client.app).dependency_overrides[get_config_publisher] = lambda: publisher
    device_id = client.get(f"{API}/devices", headers=user_headers).json()["items"][0]["id"]

    response = client.delete(f"{API}/devices/{device_id}", headers=user_headers)

    assert response.status_code == 204, response.text
    assert publisher.messages == [OutgoingMessage(topic_for(SERIAL, "config"), "")]


def test_deleted_account_clears_configs_of_its_devices(
    client: TestClient, user_headers: dict[str, str], device_token: str
) -> None:
    publisher = RecordingPublisher()
    cast(FastAPI, client.app).dependency_overrides[get_config_publisher] = lambda: publisher

    response = client.post(
        f"{API}/users/me/delete", headers=user_headers, json={"password": DEFAULT_PASSWORD}
    )

    assert response.status_code == 204, response.text
    assert publisher.messages == [OutgoingMessage(topic_for(SERIAL, "config"), "")]


def test_failed_retraction_does_not_block_device_deletion(
    client: TestClient, user_headers: dict[str, str], device_token: str
) -> None:
    cast(FastAPI, client.app).dependency_overrides[get_config_publisher] = UnreachableBroker
    device_id = client.get(f"{API}/devices", headers=user_headers).json()["items"][0]["id"]

    response = client.delete(f"{API}/devices/{device_id}", headers=user_headers)

    assert response.status_code == 204, response.text
    assert client.get(f"{API}/devices/{device_id}", headers=user_headers).status_code == 404
