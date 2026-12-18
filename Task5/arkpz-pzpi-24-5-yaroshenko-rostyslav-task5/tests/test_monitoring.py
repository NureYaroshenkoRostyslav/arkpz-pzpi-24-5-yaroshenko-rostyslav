from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.constants import Tokens
from tests.conftest import API


class ColdChain:
    def __init__(self, client: TestClient, admin: dict[str, str], user: dict[str, str]) -> None:
        self.client = client
        self.user = user
        self._admin = admin
        self.location_id = self._post("/locations", user, {"name": "Холодильник", "kind": "fridge"})["id"]
        self.add_drug("Лантус", storage_temp_min=2, storage_temp_max=8)
        created = self._post(
            "/devices", user, {"serial_number": "LL-1", "name": "Модуль", "location_id": self.location_id}
        )
        self.device_id = created["device"]["id"]
        self.device_headers = {Tokens.DEVICE_HEADER: created["device_token"]}

    def add_drug(self, name: str, **storage: object) -> str:
        drug = self._post("/drugs", self._admin, {"trade_name": name, "dosage_form": "розчин", **storage})
        item = {
            "drug_id": drug["id"],
            "quantity": 5,
            "unit": "шт.",
            "expiry_date": "2099-01-01",
            "location_id": self.location_id,
        }
        return str(self._post("/cabinet", self.user, item)["id"])

    def send(self, start: datetime, *temperatures: float, battery: int | None = None) -> dict[str, Any]:
        readings = [
            {"measured_at": (start + timedelta(minutes=index)).isoformat(), "temperature_c": value}
            for index, value in enumerate(temperatures)
        ]
        payload = {"readings": readings, "battery_level": battery}
        return self._post("/telemetry", self.device_headers, payload)

    def add_location(self, name: str) -> str:
        return str(self._post("/locations", self.user, {"name": name})["id"])

    def move(self, path: str, location_id: str) -> None:
        response = self.client.patch(f"{API}{path}", headers=self.user, json={"location_id": location_id})
        assert response.status_code == 200, response.text

    def readings(self, location_id: str) -> list[float]:
        response = self.client.get(f"{API}/telemetry/locations/{location_id}", headers=self.user)
        return [float(reading["temperature_c"]) for reading in response.json()]

    def maximum_mkt(self, location_id: str) -> list[float | None]:
        items = self.client.get(f"{API}/locations/{location_id}/risk", headers=self.user).json()["items"]
        return [item["mkt_24h_c"] and float(item["mkt_24h_c"]) for item in items]

    def alerts(self) -> list[dict[str, Any]]:
        page: dict[str, Any] = self.client.get(f"{API}/alerts", headers=self.user).json()
        return list(page["items"])

    def notifications(self) -> list[str]:
        page = self.client.get(f"{API}/users/me/notifications", headers=self.user).json()
        return sorted(item["kind"] for item in page["items"])

    def _post(self, path: str, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
        response = self.client.post(f"{API}{path}", headers=headers, json=payload)
        assert response.is_success, response.text
        body: dict[str, Any] = response.json()
        return body


@pytest.fixture
def chain(client: TestClient, admin_headers: dict[str, str], user_headers: dict[str, str]) -> ColdChain:
    return ColdChain(client, admin_headers, user_headers)


def _minutes_ago(minutes: int) -> datetime:
    return datetime.now(UTC) - timedelta(minutes=minutes)


def test_device_receives_limits_from_stored_drugs(chain: ColdChain) -> None:
    config = chain.send(_minutes_ago(5), 5)["config"]

    assert (float(config["temperature_min_c"]), float(config["temperature_max_c"])) == (2, 8)


def test_incident_is_opened_escalated_and_closed_once(chain: ColdChain) -> None:
    start = _minutes_ago(30)

    chain.send(start, 5, 9, 9)
    assert chain.alerts() == []

    chain.send(start + timedelta(minutes=3), 9)
    opened = chain.alerts()
    assert [(alert["status"], alert["severity"]) for alert in opened] == [("active", "warning")]

    chain.send(start + timedelta(minutes=4), 11)
    chain.send(start + timedelta(minutes=5), 5)
    closed = chain.alerts()

    assert [alert["id"] for alert in closed] == [opened[0]["id"]]
    assert (closed[0]["status"], closed[0]["severity"]) == ("closed", "critical")
    assert float(closed[0]["max_deviation"]) == 3
    assert chain.notifications() == ["incident_closed", "incident_opened", "incident_opened"]


def test_repeated_batch_does_not_duplicate_incident(chain: ColdChain) -> None:
    start = _minutes_ago(30)
    chain.send(start, 9, 9, 9, 5)

    repeated = chain.send(start, 9, 9, 9, 5)

    assert repeated["accepted"] == 0
    assert len(chain.alerts()) == 1


def test_late_readings_extend_existing_incident(chain: ColdChain) -> None:
    start = _minutes_ago(30)
    chain.send(start + timedelta(minutes=10), 9, 9, 9)

    chain.send(start + timedelta(minutes=8), 9, 9)
    alerts = chain.alerts()

    assert len(alerts) == 1
    assert datetime.fromisoformat(alerts[0]["started_at"]) == start + timedelta(minutes=8)


def test_reading_from_future_is_rejected(chain: ColdChain) -> None:
    measured_at = (datetime.now(UTC) + timedelta(days=1)).isoformat()

    response = chain.client.post(
        f"{API}/telemetry",
        headers=chain.device_headers,
        json={"readings": [{"measured_at": measured_at, "temperature_c": 5}]},
    )

    assert response.status_code == 422


def test_low_battery_is_reported_once(chain: ColdChain) -> None:
    chain.send(_minutes_ago(10), 5, battery=14)
    chain.send(_minutes_ago(9), 5, battery=13)

    assert chain.notifications() == ["low_battery"]


def test_location_state_reports_conflict(chain: ColdChain) -> None:
    chain.add_drug("Сироп", storage_temp_min=15, storage_temp_max=25)
    chain.send(_minutes_ago(2), 5)

    state = chain.client.get(f"{API}/locations/{chain.location_id}/state", headers=chain.user).json()

    assert state["connection"] == "online"
    assert float(state["temperature_c"]) == 5
    assert state["conditions"]["temperature_min_c"] is None
    assert [conflict["colder_drug"] for conflict in state["conflicts"]] == ["Лантус"]


def test_free_plan_allows_single_device(chain: ColdChain) -> None:
    response = chain.client.post(
        f"{API}/devices", headers=chain.user, json={"serial_number": "LL-2", "name": "Другий"}
    )

    assert response.status_code == 403


def test_moving_device_closes_active_incident(chain: ColdChain) -> None:
    chain.send(_minutes_ago(5), 9, 9, 9)

    chain.client.patch(f"{API}/devices/{chain.device_id}", headers=chain.user, json={"location_id": None})

    assert [alert["status"] for alert in chain.alerts()] == ["closed"]


def test_readings_stay_with_location_where_they_were_measured(chain: ColdChain) -> None:
    shelf_id = chain.add_location("Полиця")
    chain.send(_minutes_ago(30), 20, 20, 20)

    chain.move(f"/devices/{chain.device_id}", shelf_id)
    chain.send(_minutes_ago(10), 21)
    chain.send(datetime.now(UTC), 22)

    assert chain.readings(chain.location_id) == [20, 20, 20]
    assert chain.readings(shelf_id) == [22]


def test_item_risk_follows_item_between_locations(chain: ColdChain) -> None:
    item_id = chain.add_drug("Інсулін", storage_temp_min=2, storage_temp_max=8)
    shelf_id = chain.add_location("Полиця")
    chain.send(datetime.now(UTC), 12)

    chain.move(f"/cabinet/{item_id}", shelf_id)
    chain.send(datetime.now(UTC), 30)

    assert chain.maximum_mkt(shelf_id) == [pytest.approx(12, abs=0.01)]
