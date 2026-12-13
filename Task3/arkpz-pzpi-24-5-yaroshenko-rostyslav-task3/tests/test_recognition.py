from collections.abc import Callable
from io import BytesIO

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.api.deps import get_package_reader
from app.core.constants import PlanLimitDefaults
from app.core.exceptions import DomainValidationError
from app.integrations.vision import PackageText, TesseractPackageReader, decode_grayscale, estimate_skew
from tests.conftest import API, make_jpeg

UseReader = Callable[["FakeReader"], None]

EAN_LEFT = (
    "0001101",
    "0011001",
    "0010011",
    "0111101",
    "0100011",
    "0110001",
    "0101111",
    "0111011",
    "0110111",
    "0001011",
)
EAN_PARITY = (
    "LLLLLL",
    "LLGLGG",
    "LLGGLG",
    "LLGGGL",
    "LGLLGG",
    "LGGLLG",
    "LGGGLL",
    "LGLGLG",
    "LGLGGL",
    "LGGLGL",
)
EAN_RIGHT = [pattern.translate(str.maketrans("01", "10")) for pattern in EAN_LEFT]


class FakeReader:
    def __init__(self, text: str = "", barcode: str | None = None) -> None:
        self._result = PackageText(barcode, text)

    def read(self, content: bytes) -> PackageText:
        return self._result


def _ean13_image(code: str) -> bytes:
    left_half = "".join(
        EAN_LEFT[int(digit)] if kind == "L" else EAN_RIGHT[int(digit)][::-1]
        for digit, kind in zip(code[1:7], EAN_PARITY[int(code[0])], strict=True)
    )
    right_half = "".join(EAN_RIGHT[int(digit)] for digit in code[7:])
    bits = f"101{left_half}01010{right_half}101"
    row = np.repeat([0 if bit == "1" else 255 for bit in bits], 4).astype(np.uint8)
    buffer = BytesIO()
    bars = np.pad(np.tile(row, (160, 1)), 200, constant_values=255)
    Image.fromarray(cv2.GaussianBlur(bars, (3, 3), 0)).save(buffer, "PNG")
    return buffer.getvalue()


def _upload(client: TestClient, headers: dict[str, str], **data: str) -> dict:
    response = client.post(
        f"{API}/recognitions",
        headers=headers,
        files={"image": ("box.jpg", make_jpeg(), "image/jpeg")},
        data=data,
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def use_reader(client: TestClient) -> UseReader:
    def override(reader: FakeReader) -> None:
        app = client.app
        assert isinstance(app, FastAPI)
        app.dependency_overrides[get_package_reader] = lambda: reader

    return override


def test_client_barcode_matches_drug(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str]
) -> None:
    body = _upload(client, user_headers, barcode="4820000000017")

    assert body["status"] == "done"
    assert body["matched_drug"]["id"] == drug["id"]
    assert body["is_confirmed"] is False


def test_package_text_matches_drug(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str], use_reader: UseReader
) -> None:
    use_reader(FakeReader("ПАРАЦЕТАМОЛ 500 мг таблетки"))

    body = _upload(client, user_headers)

    assert body["status"] == "done"
    assert body["matched_drug"]["id"] == drug["id"]
    assert float(body["confidence"]) >= 0.85


def test_uncertain_text_returns_candidates_for_confirmation(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str], use_reader: UseReader
) -> None:
    use_reader(FakeReader("Парацетамол таблетки"))

    body = _upload(client, user_headers)
    confirmed = client.post(
        f"{API}/recognitions/{body['id']}/confirm", headers=user_headers, json={"drug_id": drug["id"]}
    ).json()

    assert body["status"] == "ambiguous"
    assert body["matched_drug"] is None
    assert [candidate["drug_id"] for candidate in body["candidates"]] == [drug["id"]]
    assert confirmed["status"] == "done"
    assert confirmed["is_confirmed"] is True


def test_unreadable_package_requires_manual_search(
    client: TestClient, drug: dict[str, object], user_headers: dict[str, str], use_reader: UseReader
) -> None:
    use_reader(FakeReader())

    assert _upload(client, user_headers)["status"] == "failed"


def test_free_plan_limits_recognitions(
    client: TestClient, user_headers: dict[str, str], use_reader: UseReader
) -> None:
    use_reader(FakeReader())
    limit = PlanLimitDefaults.FREE_RECOGNITIONS_PER_MONTH
    for _ in range(limit):
        _upload(client, user_headers)

    response = client.post(
        f"{API}/recognitions", headers=user_headers, files={"image": ("box.jpg", make_jpeg(), "image/jpeg")}
    )
    usage = client.get(f"{API}/users/me/usage", headers=user_headers).json()

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "plan_limit_exceeded"
    assert usage["recognitions_per_month"] == {"used": limit, "limit": limit}


def test_broken_image_is_rejected_and_not_counted(client: TestClient, user_headers: dict[str, str]) -> None:
    response = client.post(
        f"{API}/recognitions",
        headers=user_headers,
        files={"image": ("box.jpg", b"\xff\xd8\xff broken", "image/jpeg")},
    )
    usage = client.get(f"{API}/users/me/usage", headers=user_headers).json()

    assert response.status_code == 422
    assert usage["recognitions_per_month"]["used"] == 0


def test_reader_decodes_ean13_from_image() -> None:
    result = TesseractPackageReader(None).read(_ean13_image("4820000000017"))

    assert result.barcode == "4820000000017"


def test_large_image_is_downscaled_and_garbage_rejected() -> None:
    assert decode_grayscale(make_jpeg((4000, 2000))).shape == (900, 1800)
    with pytest.raises(DomainValidationError):
        decode_grayscale(b"not an image")


def test_decompression_bomb_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)

    with pytest.raises(DomainValidationError) as error:
        decode_grayscale(make_jpeg())

    assert error.value.message_key == "image_too_large"


def test_skew_is_estimated() -> None:
    canvas = np.full((400, 800), 255, dtype=np.uint8)
    cv2.rectangle(canvas, (150, 170), (650, 230), 0, -1)
    rotation = cv2.getRotationMatrix2D((400, 200), -6, 1.0)
    rotated = np.asarray(cv2.warpAffine(canvas, rotation, (800, 400), borderValue=255), dtype=np.uint8)

    assert estimate_skew(rotated) == pytest.approx(6, abs=1)
