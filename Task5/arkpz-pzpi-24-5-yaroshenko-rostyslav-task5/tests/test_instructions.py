from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AdaptedInstruction
from tests.conftest import API

INSTRUCTION = {
    "language": "uk",
    "indications": "Біль, гарячка, мігрень.",
    "dosage": "Дорослим по 1 таблетці до 4 разів на добу. Не більше 8 таблеток на добу.",
    "contraindications": "Виразкова хвороба, дитячий вік до 6 років, алкоголізм.",
    "side_effects": "Нудота.",
    "contraindication_tags": ["peptic_ulcer", "children_under_6"],
    "dosage_rules": [
        {"text": "По 1 таблетці до 4 разів на добу", "min_age_years": 12},
        {"text": "По 1/2 таблетки до 4 разів на добу", "min_age_years": 6, "max_age_years": 12},
    ],
}


def test_adapted_instruction_is_simplified_personalized_and_cached(
    client: TestClient,
    drug: dict[str, object],
    admin_headers: dict[str, str],
    user_headers: dict[str, str],
    db: Session,
) -> None:
    client.post(f"{API}/drugs/{drug['id']}/instructions", headers=admin_headers, json=INSTRUCTION)
    profile = client.post(
        f"{API}/users/me/profiles",
        headers=user_headers,
        json={
            "display_name": "Мама",
            "birth_date": "1960-01-01",
            "chronic_conditions": "виразка шлунка",
            "is_primary": True,
        },
    ).json()
    url = f"{API}/drugs/{drug['id']}/instruction/adapted"

    first = client.get(url, headers=user_headers)
    client.get(url, headers=user_headers)
    body = first.json()

    assert first.status_code == 200, first.text
    assert body["is_validated"] is True
    assert [section["section"] for section in body["sections"]] == [
        "indications",
        "dosage",
        "contraindications",
    ]
    assert len(body["sections"][2]["items"]) == 3
    assert body["personalization"]["profile_id"] == profile["id"]
    assert [warning["tag"] for warning in body["personalization"]["warnings"]] == ["peptic_ulcer"]
    assert body["personalization"]["dosage"] == ["По 1 таблетці до 4 разів на добу"]
    assert db.scalar(select(func.count()).select_from(AdaptedInstruction)) == 1


def test_foreign_profile_cannot_be_used(
    client: TestClient, drug: dict[str, object], admin_headers: dict[str, str], user_headers: dict[str, str]
) -> None:
    client.post(f"{API}/drugs/{drug['id']}/instructions", headers=admin_headers, json=INSTRUCTION)
    foreign = client.post(
        f"{API}/users/me/profiles", headers=admin_headers, json={"display_name": "Чужий"}
    ).json()

    response = client.get(
        f"{API}/drugs/{drug['id']}/instruction/adapted",
        headers=user_headers,
        params={"profile_id": foreign["id"]},
    )

    assert response.status_code == 404
