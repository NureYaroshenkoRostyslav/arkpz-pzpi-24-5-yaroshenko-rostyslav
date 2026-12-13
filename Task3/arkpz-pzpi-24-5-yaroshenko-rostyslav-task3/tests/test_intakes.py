from datetime import timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.core.constants import IntakeRules, PlanLimitDefaults
from tests.conftest import API, local_today


class Cabinet:
    def __init__(self, client: TestClient, headers: dict[str, str]) -> None:
        self.client = client
        self.headers = headers

    def add_item(self, drug_id: object, expiry_days: int = 365) -> str:
        response = self.client.post(
            f"{API}/cabinet",
            headers=self.headers,
            json={
                "drug_id": drug_id,
                "quantity": 5,
                "unit": "табл.",
                "expiry_date": (local_today() + timedelta(days=expiry_days)).isoformat(),
            },
        )
        assert response.status_code == 201, response.text
        return str(response.json()["id"])

    def update_item(self, item_id: str, **changes: object) -> None:
        response = self.client.patch(f"{API}/cabinet/{item_id}", headers=self.headers, json=changes)
        assert response.status_code == 200, response.text

    def schedule(self, item_id: str, dose: int = 1) -> httpx2.Response:
        return self.client.post(
            f"{API}/schedules",
            headers=self.headers,
            json={
                "cabinet_item_id": item_id,
                "dose_amount": dose,
                "dose_unit": "табл.",
                "intake_times": ["09:00"],
                "start_date": local_today().isoformat(),
            },
        )

    def intakes(self) -> list[dict[str, Any]]:
        return list(self.client.get(f"{API}/intakes", headers=self.headers).json()["items"])

    def mark(self, intake_id: str, status: str) -> httpx2.Response:
        return self.client.patch(f"{API}/intakes/{intake_id}", headers=self.headers, json={"status": status})


@pytest.fixture
def cabinet(client: TestClient, user_headers: dict[str, str]) -> Cabinet:
    return Cabinet(client, user_headers)


def test_snooze_is_limited(cabinet: Cabinet, drug: dict[str, object]) -> None:
    cabinet.schedule(cabinet.add_item(drug["id"]))
    intake_id = cabinet.intakes()[0]["id"]

    allowed = [cabinet.mark(intake_id, "snoozed") for _ in range(IntakeRules.MAX_SNOOZES)]
    rejected = cabinet.mark(intake_id, "snoozed")

    assert [response.status_code for response in allowed] == [200, 200, 200]
    assert allowed[0].json()["snoozed_until"] is not None
    assert rejected.status_code == 422
    assert "не більше ніж 3" in rejected.json()["error"]["message"]


def test_low_stock_is_reported_after_intake(cabinet: Cabinet, drug: dict[str, object]) -> None:
    cabinet.schedule(cabinet.add_item(drug["id"]), dose=2)

    cabinet.mark(cabinet.intakes()[0]["id"], "taken")
    page = cabinet.client.get(f"{API}/users/me/notifications", headers=cabinet.headers).json()

    assert [item["kind"] for item in page["items"]] == ["low_stock"]
    assert "3 табл." in page["items"][0]["body"]


def test_expired_item_cannot_be_scheduled(cabinet: Cabinet, drug: dict[str, object]) -> None:
    response = cabinet.schedule(cabinet.add_item(drug["id"], expiry_days=-1))

    assert response.status_code == 422
    assert "прострочений" in response.json()["error"]["message"]


def test_intakes_are_not_planned_after_expiry(cabinet: Cabinet, drug: dict[str, object]) -> None:
    cabinet.schedule(cabinet.add_item(drug["id"], expiry_days=2))

    days = [intake["planned_at"][:10] for intake in cabinet.intakes()]

    assert max(days) == (local_today() + timedelta(days=2)).isoformat()


def test_free_plan_limits_scheduled_drugs(cabinet: Cabinet, admin_headers: dict[str, str]) -> None:
    codes = []
    for index in range(PlanLimitDefaults.FREE_SCHEDULED_DRUGS + 1):
        payload = {"trade_name": f"Препарат {index}", "dosage_form": "таблетки"}
        created = cabinet.client.post(f"{API}/drugs", headers=admin_headers, json=payload).json()
        codes.append(cabinet.schedule(cabinet.add_item(created["id"])).status_code)

    assert codes == [201, 201, 201, 403]


def test_adherence_without_past_intakes_is_empty(cabinet: Cabinet) -> None:
    body = cabinet.client.get(f"{API}/intakes/adherence", headers=cabinet.headers).json()

    assert body["planned"] == 0
    assert body["adherence_percent"] is None


@pytest.mark.parametrize("status", ["finished", "expired"])
def test_unused_item_stops_schedule(cabinet: Cabinet, drug: dict[str, object], status: str) -> None:
    item_id = cabinet.add_item(drug["id"])
    cabinet.schedule(item_id)

    cabinet.update_item(item_id, status=status)
    schedules = cabinet.client.get(f"{API}/schedules", headers=cabinet.headers).json()["items"]

    assert [schedule["is_active"] for schedule in schedules] == [False]
    assert cabinet.intakes() == []


def test_changed_expiry_date_updates_plan(cabinet: Cabinet, drug: dict[str, object]) -> None:
    item_id = cabinet.add_item(drug["id"])
    cabinet.schedule(item_id)
    last_day = (local_today() + timedelta(days=2)).isoformat()

    cabinet.update_item(item_id, expiry_date=last_day)

    assert max(intake["planned_at"][:10] for intake in cabinet.intakes()) == last_day
