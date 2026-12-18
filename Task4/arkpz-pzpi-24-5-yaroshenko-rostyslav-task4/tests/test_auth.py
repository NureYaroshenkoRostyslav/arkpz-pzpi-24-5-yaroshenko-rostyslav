from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import HealthProfile, User
from tests.conftest import API, DEFAULT_PASSWORD

REGISTER_PAYLOAD = {
    "email": "New.User@Example.com",
    "password": DEFAULT_PASSWORD,
    "full_name": "Нова Користувачка",
    "timezone": "Europe/Kyiv",
}


def test_register_creates_user_with_primary_profile(client: TestClient, db: Session) -> None:
    response = client.post(f"{API}/auth/register", json=REGISTER_PAYLOAD)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.user@example.com"
    assert "password_hash" not in body
    user = db.scalar(select(User).where(User.email == "new.user@example.com"))
    assert user is not None
    assert user.password_hash != DEFAULT_PASSWORD
    profile = db.scalar(select(HealthProfile).where(HealthProfile.owner_id == user.id))
    assert profile is not None
    assert profile.is_primary


def test_register_duplicate_email_returns_localized_conflict(client: TestClient) -> None:
    client.post(f"{API}/auth/register", json=REGISTER_PAYLOAD)

    uk = client.post(f"{API}/auth/register", json=REGISTER_PAYLOAD)
    en = client.post(f"{API}/auth/register", json=REGISTER_PAYLOAD, headers={"Accept-Language": "en-US"})

    assert uk.status_code == en.status_code == 409
    assert uk.json()["error"]["message"] == "Користувач з такою електронною поштою вже існує"
    assert en.json()["error"]["message"] == "A user with this email already exists"


def test_register_rejects_weak_password_and_unknown_timezone(client: TestClient) -> None:
    response = client.post(
        f"{API}/auth/register",
        json={**REGISTER_PAYLOAD, "password": "123", "timezone": "Mars/Base"},
    )

    assert response.status_code == 422
    fields = {tuple(item["location"])[-1] for item in response.json()["error"]["details"]}
    assert {"password", "timezone"} <= fields


def test_login_refresh_and_logout_flow(client: TestClient) -> None:
    client.post(f"{API}/auth/register", json=REGISTER_PAYLOAD)

    tokens = client.post(
        f"{API}/auth/login", json={"email": "new.user@example.com", "password": DEFAULT_PASSWORD}
    ).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.get(f"{API}/users/me", headers=headers).status_code == 200

    refreshed = client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    reused = client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401

    assert client.post(f"{API}/auth/logout", headers=headers).status_code == 204
    after_logout = client.post(
        f"{API}/auth/refresh", json={"refresh_token": refreshed.json()["refresh_token"]}
    )
    assert after_logout.status_code == 401


def test_login_with_wrong_password_fails(client: TestClient) -> None:
    client.post(f"{API}/auth/register", json=REGISTER_PAYLOAD)

    response = client.post(
        f"{API}/auth/login", json={"email": "new.user@example.com", "password": "WrongPassw0rd"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_protected_endpoint_requires_token(client: TestClient) -> None:
    assert client.get(f"{API}/users/me").status_code == 401
    invalid = client.get(f"{API}/users/me", headers={"Authorization": "Bearer invalid"})
    assert invalid.status_code == 401
