from datetime import UTC, date, datetime, time, timedelta

from fastapi.testclient import TestClient

from app.services.schedules import build_intake_moments
from tests.conftest import API, local_today


def _create_item(client: TestClient, headers: dict[str, str], drug_id: object, **extra: object) -> dict:
    payload = {"drug_id": drug_id, "quantity": 20, "unit": "табл.", "expiry_date": "2028-06-30", **extra}
    response = client.post(f"{API}/cabinet", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_location_names_are_unique_per_user(client: TestClient, user_headers: dict[str, str]) -> None:
    first = client.post(
        f"{API}/locations", headers=user_headers, json={"name": "Холодильник", "kind": "fridge"}
    )
    second = client.post(f"{API}/locations", headers=user_headers, json={"name": "Холодильник"})

    assert first.status_code == 201
    assert second.status_code == 409


def test_cabinet_item_crud_and_filters(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str]
) -> None:
    location = client.post(f"{API}/locations", headers=user_headers, json={"name": "Шафа"}).json()
    item = _create_item(client, user_headers, drug["id"], location_id=location["id"])
    _create_item(client, user_headers, drug["id"], expiry_date="2027-01-01")

    expiring = client.get(
        f"{API}/cabinet", headers=user_headers, params={"expires_before": "2027-06-01"}
    ).json()
    in_location = client.get(
        f"{API}/cabinet", headers=user_headers, params={"location_id": location["id"]}
    ).json()
    updated = client.patch(
        f"{API}/cabinet/{item['id']}", headers=user_headers, json={"quantity": 5, "status": "finished"}
    )

    assert item["drug"]["trade_name"] == "Парацетамол"
    assert item["location"]["name"] == "Шафа"
    assert expiring["total"] == 1
    assert in_location["total"] == 1
    assert updated.json()["status"] == "finished"
    assert client.delete(f"{API}/cabinet/{item['id']}", headers=user_headers).status_code == 204


def test_cannot_use_foreign_location(
    client: TestClient,
    drug: dict[str, object],
    user_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    foreign = client.post(f"{API}/locations", headers=admin_headers, json={"name": "Чужа"}).json()

    response = client.post(
        f"{API}/cabinet",
        headers=user_headers,
        json={
            "drug_id": drug["id"],
            "quantity": 1,
            "unit": "уп.",
            "expiry_date": "2028-01-01",
            "location_id": foreign["id"],
        },
    )

    assert response.status_code == 404


def test_schedule_generates_intakes_and_taking_reduces_stock(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str]
) -> None:
    item = _create_item(client, user_headers, drug["id"])
    start = local_today() + timedelta(days=1)
    schedule = client.post(
        f"{API}/schedules",
        headers=user_headers,
        json={
            "cabinet_item_id": item["id"],
            "dose_amount": 2,
            "dose_unit": "табл.",
            "intake_times": ["20:00", "08:00", "08:00"],
            "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=2)).isoformat(),
        },
    )
    intakes = client.get(f"{API}/intakes", headers=user_headers, params={"limit": 100}).json()

    assert schedule.status_code == 201
    assert schedule.json()["intake_times"] == ["08:00:00", "20:00:00"]
    assert intakes["total"] == 6

    intake_id = intakes["items"][0]["id"]
    taken = client.patch(f"{API}/intakes/{intake_id}", headers=user_headers, json={"status": "taken"})
    again = client.patch(f"{API}/intakes/{intake_id}", headers=user_headers, json={"status": "missed"})
    stock = client.get(f"{API}/cabinet/{item['id']}", headers=user_headers).json()

    assert taken.json()["status"] == "taken"
    assert taken.json()["taken_at"] is not None
    assert again.status_code == 422
    assert float(stock["quantity"]) == 18


def test_schedule_with_invalid_dates_is_rejected(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str]
) -> None:
    item = _create_item(client, user_headers, drug["id"])

    response = client.post(
        f"{API}/schedules",
        headers=user_headers,
        json={
            "cabinet_item_id": item["id"],
            "dose_amount": 1,
            "dose_unit": "табл.",
            "intake_times": ["09:00"],
            "start_date": "2027-02-10",
            "end_date": "2027-02-01",
        },
    )

    assert response.status_code == 422


def test_intake_moments_respect_user_timezone() -> None:
    now = datetime(2027, 3, 1, 0, 0, tzinfo=UTC)

    moments = build_intake_moments(
        [time(9, 0)], date(2027, 3, 1), date(2027, 3, 2), "Europe/Kyiv", now, horizon_days=30
    )

    assert moments == [
        datetime(2027, 3, 1, 7, 0, tzinfo=UTC),
        datetime(2027, 3, 2, 7, 0, tzinfo=UTC),
    ]


def test_recognition_by_barcode_matches_drug(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{API}/recognitions",
        headers=user_headers,
        files={"image": ("box.jpg", b"\xff\xd8\xff fake-jpeg", "image/jpeg")},
        data={"barcode": "4820000000017"},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "done"
    assert response.json()["matched_drug"]["id"] == drug["id"]


def test_recognition_rejects_non_image(client: TestClient, user_headers: dict[str, str]) -> None:
    response = client.post(
        f"{API}/recognitions",
        headers=user_headers,
        files={"image": ("notes.txt", b"hello", "text/plain")},
    )

    assert response.status_code == 422
