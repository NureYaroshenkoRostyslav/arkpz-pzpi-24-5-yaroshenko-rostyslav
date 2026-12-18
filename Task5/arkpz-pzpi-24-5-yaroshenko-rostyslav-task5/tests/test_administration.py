import json
import zipfile
from collections.abc import Callable
from typing import Any

import pytest
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.constants import PlanLimitDefaults
from app.core.enums import UserRole
from app.models import ActiveSubstance, Drug, Manufacturer, User, drug_substances
from tests.conftest import API, DEFAULT_PASSWORD

ADMIN = f"{API}/admin"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/statistics"),
        ("get", "/settings"),
        ("put", "/settings"),
        ("get", "/catalog/export"),
        ("get", "/backups"),
        ("post", "/backups"),
        ("get", "/certificates"),
        ("get", "/certificates/revocation-list"),
        ("get", "/jobs"),
        ("post", "/jobs/database_backup/run"),
    ],
)
def test_administration_is_closed_for_users(
    client: TestClient, user_headers: dict[str, str], method: str, path: str
) -> None:
    body: dict[str, object] | None = {} if method == "put" else None

    assert client.request(method, f"{ADMIN}{path}", headers=user_headers, json=body).status_code == 403


def test_plan_settings_change_user_limits(
    client: TestClient, admin_headers: dict[str, str], user_headers: dict[str, str]
) -> None:
    updated = client.put(f"{ADMIN}/settings", headers=admin_headers, json={"plans": {"free": {"devices": 0}}})
    device = client.post(
        f"{API}/devices", headers=user_headers, json={"serial_number": "LL-1", "name": "Модуль"}
    )
    unknown = client.put(f"{ADMIN}/settings", headers=admin_headers, json={"unknown": 1})

    assert updated.status_code == 200
    assert updated.json()["intakes"]["max_snoozes"] == 3
    assert updated.json()["plans"]["free"] == {
        "recognitions_per_month": PlanLimitDefaults.FREE_RECOGNITIONS_PER_MONTH,
        "scheduled_drugs": PlanLimitDefaults.FREE_SCHEDULED_DRUGS,
        "devices": 0,
    }
    assert device.status_code == 403
    assert unknown.status_code == 422


@pytest.mark.parametrize("file_format", ["json", "csv"])
def test_catalog_round_trip(
    client: TestClient, drug: dict[str, object], admin_headers: dict[str, str], file_format: str
) -> None:
    exported = client.get(f"{ADMIN}/catalog/export", headers=admin_headers, params={"format": file_format})
    client.delete(f"{API}/drugs/{drug['id']}", headers=admin_headers)

    def import_file(dry_run: bool = False) -> dict[str, Any]:
        response = client.post(
            f"{ADMIN}/catalog/import",
            headers=admin_headers,
            params={"format": file_format, "dry_run": dry_run},
            files={"file": (f"catalog.{file_format}", exported.content)},
        )
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        return body

    preview, created, repeated = import_file(dry_run=True), import_file(), import_file()
    restored = client.get(f"{API}/drugs/barcode/4820000000017", headers=admin_headers).json()

    assert (preview["applied"], preview["created"]) == (False, 1)
    assert (created["applied"], created["created"]) == (True, 1)
    assert (repeated["created"], repeated["updated"]) == (0, 1)
    assert restored["trade_name"] == drug["trade_name"]


def test_invalid_catalog_is_rejected_completely(client: TestClient, admin_headers: dict[str, str]) -> None:
    rows = [{"trade_name": "Добрий", "dosage_form": "таблетки"}, {"trade_name": ""}]

    result = client.post(
        f"{ADMIN}/catalog/import",
        headers=admin_headers,
        files={"file": ("catalog.json", json.dumps(rows).encode())},
    ).json()

    assert result["applied"] is False
    assert {error["row"] for error in result["errors"]} == {2}
    assert client.get(f"{API}/drugs", headers=admin_headers).json()["total"] == 0


def test_backup_restores_deleted_data_and_ends_sessions(
    client: TestClient, drug: dict[str, object], admin_headers: dict[str, str]
) -> None:
    credentials = {"email": "admin@example.com", "password": DEFAULT_PASSWORD}
    tokens = client.post(f"{API}/auth/login", json=credentials).json()
    backup = client.post(f"{ADMIN}/backups", headers=admin_headers).json()
    client.delete(f"{API}/drugs/{drug['id']}", headers=admin_headers)

    restored = client.post(f"{ADMIN}/backups/{backup['name']}/restore", headers=admin_headers)
    refreshed = client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    logs = client.get(
        f"{ADMIN}/audit-logs", headers=admin_headers, params={"action": "admin.backup_restore"}
    ).json()

    assert restored.status_code == 200, restored.text
    assert client.get(f"{API}/drugs/{drug['id']}", headers=admin_headers).status_code == 200
    assert refreshed.status_code == 401
    assert logs["total"] == 1
    assert len(client.get(f"{ADMIN}/backups", headers=admin_headers).json()) == 2


def test_damaged_backup_is_not_restored(
    client: TestClient, drug: dict[str, object], admin_headers: dict[str, str], test_settings: Settings
) -> None:
    name = client.post(f"{ADMIN}/backups", headers=admin_headers).json()["name"]
    path = test_settings.backup_dir / name
    with zipfile.ZipFile(path) as archive:
        files = {entry: archive.read(entry) for entry in archive.namelist()}
    with zipfile.ZipFile(path, "w") as archive:
        for entry, content in {**files, "drugs": b""}.items():
            archive.writestr(entry, content)

    response = client.post(f"{ADMIN}/backups/{name}/restore", headers=admin_headers)
    missing = client.post(f"{ADMIN}/backups/missing.zip/restore", headers=admin_headers)

    assert response.status_code == 422
    assert missing.status_code == 404
    assert client.get(f"{API}/drugs/{drug['id']}", headers=admin_headers).status_code == 200


def test_certificate_is_signed_revoked_and_listed(client: TestClient, admin_headers: dict[str, str]) -> None:
    issued = client.post(
        f"{ADMIN}/certificates", headers=admin_headers, json={"host_name": "api.likolens.app"}
    ).json()
    certificate = x509.load_pem_x509_certificate(issued["certificate_pem"].encode())
    authority = x509.load_pem_x509_certificate(issued["authority_pem"].encode())
    authority_key = authority.public_key()

    certificate.verify_directly_issued_by(authority)
    revoked = client.post(
        f"{ADMIN}/certificates/{issued['certificate']['id']}/revoke", headers=admin_headers
    ).json()
    crl = x509.load_pem_x509_crl(
        client.get(f"{ADMIN}/certificates/revocation-list", headers=admin_headers).content
    )

    assert revoked["revoked_at"] is not None
    assert isinstance(authority_key, ec.EllipticCurvePublicKey)
    assert crl.is_signature_valid(authority_key)
    assert crl.get_revoked_certificate_by_serial_number(certificate.serial_number) is not None


def test_new_device_certificate_replaces_previous(
    client: TestClient, admin_headers: dict[str, str], user_headers: dict[str, str]
) -> None:
    device = client.post(
        f"{API}/devices", headers=user_headers, json={"serial_number": "LL-1", "name": "Модуль"}
    ).json()["device"]
    issued = [
        client.post(f"{ADMIN}/certificates", headers=admin_headers, json={"device_id": device["id"]})
        for _ in range(2)
    ]

    active = client.get(
        f"{ADMIN}/certificates", headers=admin_headers, params={"kind": "device", "active_only": True}
    ).json()

    assert [response.status_code for response in issued] == [201, 201]
    assert [item["id"] for item in active["items"]] == [issued[1].json()["certificate"]["id"]]
    assert "private_key_pem" not in active["items"][0]


def test_job_can_be_started_manually_and_appears_in_statistics(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    started = client.post(f"{ADMIN}/jobs/database_backup/run", headers=admin_headers).json()
    statistics = client.get(f"{ADMIN}/statistics", headers=admin_headers).json()

    assert started["status"] == "succeeded"
    assert statistics["users_by_role"]["admin"] == 1
    assert [job["name"] for job in statistics["jobs"]] == ["database_backup"]


def test_account_export_and_deletion(client: TestClient, user_headers: dict[str, str]) -> None:
    client.post(f"{API}/locations", headers=user_headers, json={"name": "Шафа"})
    url = f"{API}/users/me/delete"

    exported = client.get(f"{API}/users/me/export", headers=user_headers).json()
    wrong = client.post(url, headers=user_headers, json={"password": "wrong"})
    deleted = client.post(url, headers=user_headers, json={"password": DEFAULT_PASSWORD})

    assert [location["name"] for location in exported["locations"]] == ["Шафа"]
    assert "password_hash" not in exported["user"]
    assert wrong.status_code == 401
    assert deleted.status_code == 204
    assert client.get(f"{API}/users/me", headers=user_headers).status_code == 401


def test_admin_cannot_delete_own_account(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.post(
        f"{API}/users/me/delete", headers=admin_headers, json={"password": DEFAULT_PASSWORD}
    )

    assert response.status_code == 403


def test_only_caregiver_can_be_assigned(
    client: TestClient, create_user: Callable[..., User], user_headers: dict[str, str]
) -> None:
    create_user("caregiver@example.com", UserRole.CAREGIVER)
    create_user("other@example.com")
    profile = client.post(
        f"{API}/users/me/profiles", headers=user_headers, json={"display_name": "Мама"}
    ).json()
    url = f"{API}/users/me/profiles/{profile['id']}/caregiver"

    assigned = client.put(url, headers=user_headers, json={"email": "caregiver@example.com"})
    rejected = client.put(url, headers=user_headers, json={"email": "other@example.com"})

    assert assigned.json()["caregiver_id"] is not None
    assert rejected.status_code == 404
    assert client.delete(url, headers=user_headers).status_code == 204


@pytest.mark.parametrize("file_format", ["json", "csv"])
def test_catalog_transfer_keeps_names_and_country(
    client: TestClient, db: Session, admin_headers: dict[str, str], file_format: str
) -> None:
    db.add(
        Drug(
            trade_name="Ібупром",
            dosage_form="таблетки",
            manufacturer=Manufacturer(name="Фарма", country="Польща"),
            substances=[ActiveSubstance(inn_name="Ibuprofen", name_uk="Ібупрофен")],
        )
    )
    db.commit()
    exported = client.get(f"{ADMIN}/catalog/export", headers=admin_headers, params={"format": file_format})
    for model in (drug_substances, Drug, ActiveSubstance, Manufacturer):
        db.execute(delete(model))
    db.commit()

    response = client.post(
        f"{ADMIN}/catalog/import",
        headers=admin_headers,
        params={"format": file_format},
        files={"file": (f"catalog.{file_format}", exported.content)},
    )

    assert response.json()["applied"] is True, response.text
    assert db.execute(select(ActiveSubstance.inn_name, ActiveSubstance.name_uk)).all() == [
        ("Ibuprofen", "Ібупрофен")
    ]
    assert db.execute(select(Manufacturer.name, Manufacturer.country)).all() == [("Фарма", "Польща")]


@pytest.mark.parametrize("target", ["device", "user"])
def test_deletion_revokes_device_certificate_and_removes_photos(
    client: TestClient,
    admin_headers: dict[str, str],
    user_headers: dict[str, str],
    test_settings: Settings,
    target: str,
) -> None:
    user_id = client.get(f"{API}/users/me", headers=user_headers).json()["id"]
    photo = test_settings.upload_dir / user_id / "photo.jpg"
    photo.parent.mkdir(parents=True)
    photo.write_bytes(b"x")
    device = client.post(
        f"{API}/devices", headers=user_headers, json={"serial_number": "LL-1", "name": "Модуль"}
    ).json()["device"]
    client.post(f"{ADMIN}/certificates", headers=admin_headers, json={"device_id": device["id"]})

    if target == "device":
        deleted = client.delete(f"{API}/devices/{device['id']}", headers=user_headers)
    else:
        deleted = client.delete(f"{ADMIN}/users/{user_id}", headers=admin_headers)
    certificates = client.get(
        f"{ADMIN}/certificates", headers=admin_headers, params={"kind": "device"}
    ).json()["items"]

    assert deleted.status_code == 204
    assert [certificate["revoked_at"] is not None for certificate in certificates] == [True]
    assert photo.exists() is (target == "device")
