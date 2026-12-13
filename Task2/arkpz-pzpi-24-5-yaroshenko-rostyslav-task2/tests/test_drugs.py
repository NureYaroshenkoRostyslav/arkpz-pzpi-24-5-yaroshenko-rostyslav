from fastapi.testclient import TestClient

from tests.conftest import API

INSTRUCTION = {
    "language": "uk",
    "indications": "Біль слабкої та помірної інтенсивності, гарячка.",
    "dosage": "Дорослим по 1 таблетці до 4 разів на добу.",
    "contraindications": "Тяжкі порушення функції печінки.",
    "side_effects": "Алергічні реакції.",
    "contraindication_tags": ["liver_failure"],
}


def test_regular_user_cannot_create_drug(client: TestClient, user_headers: dict[str, str]) -> None:
    response = client.post(
        f"{API}/drugs", headers=user_headers, json={"trade_name": "X", "dosage_form": "таблетки"}
    )

    assert response.status_code == 403


def test_drug_with_substances_and_manufacturer(client: TestClient, admin_headers: dict[str, str]) -> None:
    manufacturer = client.post(
        f"{API}/manufacturers", headers=admin_headers, json={"name": "Дарниця", "country": "Україна"}
    ).json()
    substance = client.post(
        f"{API}/substances", headers=admin_headers, json={"inn_name": "Ibuprofen", "name_uk": "Ібупрофен"}
    ).json()

    response = client.post(
        f"{API}/drugs",
        headers=admin_headers,
        json={
            "trade_name": "Ібупрофен-Дарниця",
            "dosage_form": "таблетки",
            "manufacturer_id": manufacturer["id"],
            "substance_ids": [substance["id"]],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["manufacturer"]["name"] == "Дарниця"
    assert [item["inn_name"] for item in body["substances"]] == ["Ibuprofen"]


def test_fuzzy_search_tolerates_typos(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str]
) -> None:
    response = client.get(f"{API}/drugs", headers=user_headers, params={"q": "парацитамол"})

    assert response.status_code == 200
    assert response.json()["items"][0]["id"] == drug["id"]


def test_get_drug_by_barcode(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str]
) -> None:
    found = client.get(f"{API}/drugs/barcode/4820000000017", headers=user_headers)
    missing = client.get(f"{API}/drugs/barcode/4820000000024", headers=user_headers)

    assert found.status_code == 200
    assert found.json()["id"] == drug["id"]
    assert missing.status_code == 404


def test_duplicate_barcode_is_rejected(
    client: TestClient, drug: dict[str, object], admin_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{API}/drugs",
        headers=admin_headers,
        json={"trade_name": "Копія", "dosage_form": "таблетки", "barcode": "4820000000017"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_invalid_storage_range_is_rejected(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.post(
        f"{API}/drugs",
        headers=admin_headers,
        json={"trade_name": "X", "dosage_form": "розчин", "storage_temp_min": 8, "storage_temp_max": 2},
    )

    assert response.status_code == 422


def test_instruction_versions(
    client: TestClient, drug: dict[str, object], admin_headers: dict[str, str], user_headers: dict[str, str]
) -> None:
    url = f"{API}/drugs/{drug['id']}"
    client.post(f"{url}/instructions", headers=admin_headers, json=INSTRUCTION)
    second = client.post(
        f"{url}/instructions", headers=admin_headers, json={**INSTRUCTION, "dosage": "Оновлено"}
    )

    latest = client.get(f"{url}/instruction", headers=user_headers)
    english = client.get(f"{url}/instruction", headers={**user_headers, "Accept-Language": "en"})

    assert second.json()["version"] == 2
    assert latest.status_code == 200
    assert latest.json()["dosage"] == "Оновлено"
    assert english.status_code == 404


def test_drug_used_in_cabinet_cannot_be_deleted(
    client: TestClient,
    drug: dict[str, object],
    admin_headers: dict[str, str],
    user_headers: dict[str, str],
) -> None:
    client.post(
        f"{API}/cabinet",
        headers=user_headers,
        json={"drug_id": drug["id"], "quantity": 10, "unit": "табл.", "expiry_date": "2028-01-01"},
    )

    response = client.delete(f"{API}/drugs/{drug['id']}", headers=admin_headers)

    assert response.status_code == 409
