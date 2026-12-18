from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.constants import FieldLength, Uploads
from app.core.enums import Locale
from app.core.i18n import parse_accept_language
from tests.conftest import API, DEFAULT_PASSWORD, local_today


@pytest.fixture
def item(client: TestClient, drug: dict[str, object], user_headers: dict[str, str]) -> dict:
    response = client.post(
        f"{API}/cabinet",
        headers=user_headers,
        json={"drug_id": drug["id"], "quantity": 10, "unit": "табл.", "expiry_date": "2030-01-01"},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def schedule(client: TestClient, item: dict, user_headers: dict[str, str]) -> dict:
    response = client.post(
        f"{API}/schedules",
        headers=user_headers,
        json={
            "cabinet_item_id": item["id"],
            "dose_amount": 1,
            "dose_unit": "табл.",
            "intake_times": ["08:00"],
            "start_date": "2026-01-01",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _schedule_payload(item: dict, **overrides: object) -> dict:
    return {
        "cabinet_item_id": item["id"],
        "dose_amount": 1,
        "dose_unit": "табл.",
        "intake_times": ["08:00"],
        "start_date": "2026-01-01",
        **overrides,
    }


@pytest.mark.parametrize("field", ["intake_times", "is_active", "dose_amount", "dose_unit"])
def test_schedule_patch_rejects_null_for_required_field(
    client: TestClient, schedule: dict, user_headers: dict[str, str], field: str
) -> None:
    response = client.patch(f"{API}/schedules/{schedule['id']}", headers=user_headers, json={field: None})

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/users/me", {"timezone": None}),
        ("/users/me", {"full_name": None}),
        ("/cabinet/{item}", {"quantity": None}),
        ("/cabinet/{item}", {"status": None}),
        ("/locations/{location}", {"name": None}),
    ],
)
def test_patch_rejects_null_for_required_field(
    client: TestClient, item: dict, user_headers: dict[str, str], path: str, body: dict
) -> None:
    location = client.post(f"{API}/locations", headers=user_headers, json={"name": "Шафа"}).json()

    response = client.patch(
        f"{API}{path.format(item=item['id'], location=location['id'])}", headers=user_headers, json=body
    )

    assert response.status_code == 422


def test_patch_still_clears_nullable_field(
    client: TestClient, item: dict, user_headers: dict[str, str]
) -> None:
    client.patch(f"{API}/cabinet/{item['id']}", headers=user_headers, json={"note": "після їжі"})

    response = client.patch(f"{API}/cabinet/{item['id']}", headers=user_headers, json={"note": None})

    assert response.status_code == 200
    assert response.json()["note"] is None


def test_admin_cannot_null_own_role(client: TestClient, admin_headers: dict[str, str]) -> None:
    admin_id = client.get(f"{API}/users/me", headers=admin_headers).json()["id"]

    response = client.patch(f"{API}/admin/users/{admin_id}", headers=admin_headers, json={"role": None})

    assert response.status_code == 422


def test_register_accepts_name_longer_than_profile_name(client: TestClient) -> None:
    full_name = "Я" * FieldLength.PERSON_NAME
    response = client.post(
        f"{API}/auth/register",
        json={"email": "long@example.com", "password": DEFAULT_PASSWORD, "full_name": full_name},
    )
    login = client.post(f"{API}/auth/login", json={"email": "long@example.com", "password": DEFAULT_PASSWORD})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    profiles = client.get(f"{API}/users/me/profiles", headers=headers).json()["items"]

    assert response.status_code == 201
    assert response.json()["full_name"] == full_name
    assert profiles[0]["display_name"] == full_name[: FieldLength.SHORT_NAME]


@pytest.mark.parametrize("quantity", ["10000000", "1.005", "-1"])
def test_cabinet_quantity_outside_column_range_is_rejected(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str], quantity: str
) -> None:
    response = client.post(
        f"{API}/cabinet",
        headers=user_headers,
        json={"drug_id": drug["id"], "quantity": quantity, "unit": "табл.", "expiry_date": "2030-01-01"},
    )

    assert response.status_code == 422


@pytest.mark.parametrize("dose", ["100000", "0.001", "0"])
def test_schedule_dose_outside_column_range_is_rejected(
    client: TestClient, item: dict, user_headers: dict[str, str], dose: str
) -> None:
    response = client.post(
        f"{API}/schedules", headers=user_headers, json=_schedule_payload(item, dose_amount=dose)
    )

    assert response.status_code == 422


@pytest.mark.parametrize("intake_times", [["08:00", "09:00+02:00"], ["09:00+05:00"]])
def test_schedule_rejects_times_with_utc_offset(
    client: TestClient, item: dict, schedule: dict, user_headers: dict[str, str], intake_times: list[str]
) -> None:
    created = client.post(
        f"{API}/schedules", headers=user_headers, json=_schedule_payload(item, intake_times=intake_times)
    )
    updated = client.patch(
        f"{API}/schedules/{schedule['id']}", headers=user_headers, json={"intake_times": intake_times}
    )

    assert created.status_code == 422
    assert updated.status_code == 422


def test_oversized_upload_is_rejected(
    client: TestClient, user_headers: dict[str, str], test_settings: Settings
) -> None:
    content = b"\xff\xd8\xff" + b"0" * (test_settings.max_upload_mb * Uploads.BYTES_IN_MB)

    response = client.post(
        f"{API}/recognitions", headers=user_headers, files={"image": ("big.jpg", content, "image/jpeg")}
    )

    assert response.status_code == 413


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("en; q=0.9, uk; q=0.5", Locale.EN),
        ("uk;q=0.4,en-US;q=0.8", Locale.EN),
        ("en;q=0, uk", Locale.UK),
        ("de, fr;q=0.5", Locale.UK),
        (None, Locale.UK),
    ],
)
def test_accept_language_is_parsed_with_weights(header: str | None, expected: Locale) -> None:
    assert parse_accept_language(header) == expected


def test_drug_search_treats_wildcards_literally(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str]
) -> None:
    response = client.get(f"{API}/drugs", headers=user_headers, params={"q": "%"})

    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_contraindication_tag_longer_than_column_is_rejected(
    client: TestClient, drug: dict[str, object], admin_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{API}/drugs/{drug['id']}/instructions",
        headers=admin_headers,
        json={
            "language": "uk",
            "indications": "Біль",
            "dosage": "1 табл.",
            "contraindications": "Немає",
            "side_effects": "Рідко",
            "contraindication_tags": ["t" * (FieldLength.TAG + 1)],
        },
    )

    assert response.status_code == 422


def test_upload_with_mismatched_signature_is_rejected(
    client: TestClient, user_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{API}/recognitions",
        headers=user_headers,
        files={"image": ("photo.jpg", b"\x89PNG\r\n\x1a\nnot-a-jpeg", "image/jpeg")},
    )

    assert response.status_code == 422


@pytest.mark.parametrize("path", ["/intakes", "/telemetry/locations/{location}"])
def test_reversed_date_range_is_rejected(client: TestClient, user_headers: dict[str, str], path: str) -> None:
    location = client.post(f"{API}/locations", headers=user_headers, json={"name": "Шафа"}).json()
    params = {"date_from": "2026-02-01T00:00:00Z", "date_to": "2026-01-01T00:00:00Z"}

    response = client.get(f"{API}{path.format(location=location['id'])}", headers=user_headers, params=params)

    assert response.status_code == 422


def test_only_one_primary_profile_is_kept(client: TestClient, user_headers: dict[str, str]) -> None:
    first = client.post(
        f"{API}/users/me/profiles", headers=user_headers, json={"display_name": "Я", "is_primary": True}
    ).json()
    second = client.post(
        f"{API}/users/me/profiles", headers=user_headers, json={"display_name": "Син", "is_primary": True}
    ).json()

    profiles = client.get(f"{API}/users/me/profiles", headers=user_headers).json()["items"]
    primary_ids = [profile["id"] for profile in profiles if profile["is_primary"]]

    assert primary_ids == [second["id"]]
    assert first["id"] != second["id"]


def test_schedule_update_replaces_snoozed_future_intakes(
    client: TestClient, item: dict, user_headers: dict[str, str]
) -> None:
    day = (local_today() + timedelta(days=2)).isoformat()
    payload = _schedule_payload(item, start_date=day, end_date=day)
    schedule = client.post(f"{API}/schedules", headers=user_headers, json=payload).json()
    intake = client.get(f"{API}/intakes", headers=user_headers).json()["items"][0]
    client.patch(f"{API}/intakes/{intake['id']}", headers=user_headers, json={"status": "snoozed"})

    client.patch(f"{API}/schedules/{schedule['id']}", headers=user_headers, json={"is_active": False})
    remaining = client.get(f"{API}/intakes", headers=user_headers).json()

    assert remaining["total"] == 0
