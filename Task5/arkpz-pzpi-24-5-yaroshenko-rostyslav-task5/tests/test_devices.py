from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.constants import Tokens
from tests.conftest import API


def _register_device(client: TestClient, headers: dict[str, str], location_id: str | None = None) -> dict:
    response = client.post(
        f"{API}/devices",
        headers=headers,
        json={"serial_number": "LL-0001", "name": "Модуль кухня", "location_id": location_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _readings(count: int, start: datetime) -> list[dict[str, object]]:
    return [
        {
            "measured_at": (start + timedelta(minutes=index)).isoformat(),
            "temperature_c": 22.5 + index,
            "humidity": 45,
        }
        for index in range(count)
    ]


def test_device_registration_returns_token_once(client: TestClient, user_headers: dict[str, str]) -> None:
    created = _register_device(client, user_headers)
    fetched = client.get(f"{API}/devices/{created['device']['id']}", headers=user_headers).json()

    assert len(created["device_token"]) > 20
    assert "device_token" not in fetched
    assert "token_hash" not in fetched


def test_serial_number_must_be_safe_for_mqtt_topics(client: TestClient, user_headers: dict[str, str]) -> None:
    responses = [
        client.post(f"{API}/devices", headers=user_headers, json={"serial_number": serial, "name": "Модуль"})
        for serial in ("LL/1", "LL+1", "LL#1", "LL 1")
    ]

    assert [response.status_code for response in responses] == [422, 422, 422, 422]


def test_duplicate_serial_is_rejected(client: TestClient, user_headers: dict[str, str]) -> None:
    _register_device(client, user_headers)

    response = client.post(
        f"{API}/devices", headers=user_headers, json={"serial_number": "LL-0001", "name": "Інший"}
    )

    assert response.status_code == 409


def test_telemetry_ingestion_is_idempotent(client: TestClient, user_headers: dict[str, str]) -> None:
    location = client.post(f"{API}/locations", headers=user_headers, json={"name": "Кухня"}).json()
    created = _register_device(client, user_headers, location["id"])
    device_headers = {Tokens.DEVICE_HEADER: created["device_token"]}
    start = datetime.now(UTC) - timedelta(hours=1)

    first = client.post(
        f"{API}/telemetry",
        headers=device_headers,
        json={"readings": _readings(3, start), "battery_level": 87, "firmware_version": "1.0.0"},
    )
    repeated = client.post(f"{API}/telemetry", headers=device_headers, json={"readings": _readings(4, start)})
    history = client.get(f"{API}/telemetry/locations/{location['id']}", headers=user_headers).json()
    device = client.get(f"{API}/devices/{created['device']['id']}", headers=user_headers).json()

    assert first.json()["accepted"] == 3
    assert repeated.json() == {
        "accepted": 1,
        "duplicates": 3,
        "config": {
            "measure_interval_s": 60,
            "temperature_min_c": None,
            "temperature_max_c": None,
            "humidity_max": None,
        },
    }
    assert len(history) == 4
    assert device["battery_level"] == 87
    assert device["last_seen_at"] is not None


def test_telemetry_requires_valid_device_token(client: TestClient) -> None:
    payload = {"readings": _readings(1, datetime.now(UTC))}

    missing = client.post(f"{API}/telemetry", json=payload)
    invalid = client.post(f"{API}/telemetry", headers={Tokens.DEVICE_HEADER: "wrong"}, json=payload)

    assert missing.status_code == invalid.status_code == 401


def test_rotated_token_invalidates_previous(client: TestClient, user_headers: dict[str, str]) -> None:
    created = _register_device(client, user_headers)
    rotated = client.post(f"{API}/devices/{created['device']['id']}/token", headers=user_headers).json()
    payload = {"readings": _readings(1, datetime.now(UTC))}

    old = client.post(
        f"{API}/telemetry", headers={Tokens.DEVICE_HEADER: created["device_token"]}, json=payload
    )
    new = client.post(
        f"{API}/telemetry", headers={Tokens.DEVICE_HEADER: rotated["device_token"]}, json=payload
    )

    assert old.status_code == 401
    assert new.status_code == 200


def test_disabled_device_cannot_send_data(client: TestClient, user_headers: dict[str, str]) -> None:
    created = _register_device(client, user_headers)
    client.patch(
        f"{API}/devices/{created['device']['id']}", headers=user_headers, json={"status": "inactive"}
    )

    response = client.post(
        f"{API}/telemetry",
        headers={Tokens.DEVICE_HEADER: created["device_token"]},
        json={"readings": _readings(1, datetime.now(UTC))},
    )

    assert response.status_code == 403


def test_telemetry_validation_rejects_naive_time_and_out_of_range(
    client: TestClient, user_headers: dict[str, str]
) -> None:
    created = _register_device(client, user_headers)

    response = client.post(
        f"{API}/telemetry",
        headers={Tokens.DEVICE_HEADER: created["device_token"]},
        json={"readings": [{"measured_at": "2027-01-01T10:00:00", "temperature_c": 500}]},
    )

    assert response.status_code == 422
