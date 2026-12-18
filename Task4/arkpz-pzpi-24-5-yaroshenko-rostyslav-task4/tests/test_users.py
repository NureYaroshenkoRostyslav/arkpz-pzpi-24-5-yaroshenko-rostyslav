from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import User
from tests.conftest import API


def test_health_profile_medical_fields_are_encrypted(
    client: TestClient, user_headers: dict[str, str], db: Session
) -> None:
    response = client.post(
        f"{API}/users/me/profiles",
        headers=user_headers,
        json={"display_name": "Мама", "allergies": "пеніцилін", "chronic_conditions": "діабет"},
    )

    assert response.status_code == 201
    assert response.json()["allergies"] == "пеніцилін"
    raw = db.execute(
        text("SELECT allergies FROM health_profiles WHERE id = :id"), {"id": response.json()["id"]}
    ).scalar_one()
    assert "пеніцилін" not in raw


def test_user_cannot_access_foreign_profile(
    client: TestClient,
    create_user: Callable[..., User],
    login: Callable[[str], dict[str, str]],
    user_headers: dict[str, str],
) -> None:
    profile_id = client.post(
        f"{API}/users/me/profiles", headers=user_headers, json={"display_name": "Син"}
    ).json()["id"]
    create_user("other@example.com")
    other_headers = login("other@example.com")

    response = client.get(f"{API}/users/me/profiles/{profile_id}", headers=other_headers)

    assert response.status_code == 404


def test_update_me_changes_locale(client: TestClient, user_headers: dict[str, str]) -> None:
    response = client.patch(
        f"{API}/users/me", headers=user_headers, json={"locale": "en", "unit_system": "imperial"}
    )

    assert response.status_code == 200
    assert response.json()["locale"] == "en"
    assert response.json()["unit_system"] == "imperial"


def test_admin_endpoints_forbidden_for_regular_user(client: TestClient, user_headers: dict[str, str]) -> None:
    assert client.get(f"{API}/admin/users", headers=user_headers).status_code == 403
    assert client.get(f"{API}/admin/audit-logs", headers=user_headers).status_code == 403


def test_admin_blocks_user_and_action_is_audited(
    client: TestClient,
    create_user: Callable[..., User],
    login: Callable[[str], dict[str, str]],
    admin_headers: dict[str, str],
) -> None:
    target = create_user("target@example.com")
    target_headers = login("target@example.com")

    response = client.patch(
        f"{API}/admin/users/{target.id}", headers=admin_headers, json={"is_active": False}
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert client.get(f"{API}/users/me", headers=target_headers).status_code == 401
    logs = client.get(
        f"{API}/admin/audit-logs", headers=admin_headers, params={"action": "admin.user_update"}
    ).json()
    assert logs["total"] == 1
    assert logs["items"][0]["entity_id"] == str(target.id)


def test_admin_cannot_block_himself(client: TestClient, admin_headers: dict[str, str]) -> None:
    me = client.get(f"{API}/users/me", headers=admin_headers).json()

    response = client.patch(f"{API}/admin/users/{me['id']}", headers=admin_headers, json={"is_active": False})

    assert response.status_code == 403


def test_admin_user_search_is_paginated(
    client: TestClient, create_user: Callable[..., User], admin_headers: dict[str, str]
) -> None:
    for index in range(5):
        create_user(f"patient{index}@example.com")

    response = client.get(
        f"{API}/admin/users", headers=admin_headers, params={"query": "patient", "limit": 2}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["total"] == 5
    assert len(body["items"]) == 2
    assert body["limit"] == 2
