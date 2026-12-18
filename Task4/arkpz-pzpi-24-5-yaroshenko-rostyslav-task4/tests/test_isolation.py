import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.enums import AlertParameter, AlertSeverity
from app.models import Alert, Notification, User
from tests.conftest import API, local_today, make_jpeg

OwnerResources = dict[str, str]

FOREIGN_REQUESTS = [
    ("get", "/locations/{location}", None),
    ("patch", "/locations/{location}", {"name": "Чужа"}),
    ("delete", "/locations/{location}", None),
    ("get", "/cabinet/{item}", None),
    ("patch", "/cabinet/{item}", {"quantity": 1}),
    ("delete", "/cabinet/{item}", None),
    ("get", "/schedules/{schedule}", None),
    ("patch", "/schedules/{schedule}", {"is_active": False}),
    ("delete", "/schedules/{schedule}", None),
    ("patch", "/intakes/{intake}", {"status": "taken"}),
    ("get", "/devices/{device}", None),
    ("patch", "/devices/{device}", {"name": "Чужий"}),
    ("post", "/devices/{device}/token", None),
    ("delete", "/devices/{device}", None),
    ("get", "/devices/{device}/telemetry", None),
    ("get", "/telemetry/locations/{location}", None),
    ("get", "/recognitions/{recognition}", None),
    ("post", "/recognitions/{recognition}/confirm", {"drug_id": "{drug}"}),
    ("get", "/users/me/profiles/{profile}", None),
    ("patch", "/users/me/profiles/{profile}", {"display_name": "Чужий"}),
    ("delete", "/users/me/profiles/{profile}", None),
    ("post", "/users/me/notifications/{notification}/read", None),
    ("get", "/alerts/{alert}", None),
]

OWNED_LISTS = [
    "/locations",
    "/cabinet",
    "/schedules",
    "/intakes",
    "/devices",
    "/recognitions",
    "/alerts",
    "/users/me/profiles",
    "/users/me/notifications",
]


@pytest.fixture
def owner_resources(
    client: TestClient,
    db: Session,
    drug: dict[str, object],
    user_headers: dict[str, str],
) -> OwnerResources:
    def post(path: str, **kwargs: Any) -> dict[str, Any]:
        response = client.post(f"{API}{path}", headers=user_headers, **kwargs)
        assert response.status_code == 201, response.text
        body: dict[str, Any] = response.json()
        return body

    location = post("/locations", json={"name": "Холодильник", "kind": "fridge"})
    item = post(
        "/cabinet",
        json={"drug_id": drug["id"], "quantity": 10, "unit": "табл.", "expiry_date": "2030-01-01"},
    )
    schedule = post(
        "/schedules",
        json={
            "cabinet_item_id": item["id"],
            "dose_amount": 1,
            "dose_unit": "табл.",
            "intake_times": ["23:59"],
            "start_date": local_today().isoformat(),
        },
    )
    intakes = client.get(f"{API}/intakes", headers=user_headers).json()["items"]
    device = post(
        "/devices", json={"serial_number": "LL-ISO-1", "name": "Модуль", "location_id": location["id"]}
    )
    recognition = post("/recognitions", files={"image": ("box.jpg", make_jpeg(), "image/jpeg")})
    profile = post("/users/me/profiles", json={"display_name": "Донька"})

    owner_id = uuid.UUID(client.get(f"{API}/users/me", headers=user_headers).json()["id"])
    notification = Notification(user_id=owner_id, kind="intake", title="Нагадування", body="Час прийому")
    alert = Alert(
        location_id=uuid.UUID(location["id"]),
        parameter=AlertParameter.TEMPERATURE,
        severity=AlertSeverity.WARNING,
        started_at=utc_now(),
    )
    db.add_all([notification, alert])
    db.commit()

    return {
        "drug": str(drug["id"]),
        "location": location["id"],
        "item": item["id"],
        "schedule": schedule["id"],
        "intake": intakes[0]["id"],
        "device": device["device"]["id"],
        "recognition": recognition["id"],
        "profile": profile["id"],
        "notification": str(notification.id),
        "alert": str(alert.id),
    }


@pytest.fixture
def intruder_headers(
    create_user: Callable[..., User], login: Callable[[str], dict[str, str]]
) -> dict[str, str]:
    create_user("intruder@example.com")
    return login("intruder@example.com")


@pytest.mark.parametrize(("method", "path", "body"), FOREIGN_REQUESTS)
def test_foreign_resource_is_not_found(
    client: TestClient,
    owner_resources: OwnerResources,
    intruder_headers: dict[str, str],
    method: str,
    path: str,
    body: dict[str, object] | None,
) -> None:
    payload = {
        key: value.format(**owner_resources) if isinstance(value, str) else value
        for key, value in (body or {}).items()
    }
    response = client.request(
        method.upper(),
        f"{API}{path.format(**owner_resources)}",
        headers=intruder_headers,
        json=payload or None,
    )

    assert response.status_code == 404, response.text


@pytest.mark.parametrize("path", OWNED_LISTS)
def test_lists_do_not_expose_foreign_rows(
    client: TestClient,
    owner_resources: OwnerResources,
    user_headers: dict[str, str],
    intruder_headers: dict[str, str],
    path: str,
) -> None:
    owner_page = client.get(f"{API}{path}", headers=user_headers).json()
    intruder_page = client.get(f"{API}{path}", headers=intruder_headers).json()

    assert owner_page["total"] >= 1
    assert intruder_page["total"] == 0
    assert intruder_page["items"] == []
