import logging
from dataclasses import dataclass
from io import BytesIO
from typing import Any, Protocol

import cv2
import numpy as np
import pytesseract
from numpy.typing import NDArray
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.constants import ImageRules
from app.core.exceptions import DomainValidationError
from app.domain.matching import is_valid_ean13

logger = logging.getLogger(__name__)

GrayImage = NDArray[np.uint8]


@dataclass(frozen=True, slots=True)
class PackageText:
    barcode: str | None
    text: str


class PackageReader(Protocol):
    def read(self, content: bytes) -> PackageText: ...


class TesseractPackageReader:
    def __init__(self, tesseract_cmd: str | None) -> None:
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        self._barcodes = cv2.barcode.BarcodeDetector()

    def read(self, content: bytes) -> PackageText:
        gray = decode_grayscale(content)
        barcode = self._find_barcode(gray)
        if barcode is not None:
            return PackageText(barcode, "")
        return PackageText(None, self._recognize_text(enhance(gray)))

    def _find_barcode(self, gray: GrayImage) -> str | None:
        _, decoded, *_ = self._barcodes.detectAndDecodeWithType(gray)
        return next((code for code in decoded if is_valid_ean13(code)), None)

    @staticmethod
    def _recognize_text(gray: GrayImage) -> str:
        try:
            text: Any = pytesseract.image_to_string(
                gray,
                lang=ImageRules.OCR_LANGUAGES,
                config=ImageRules.OCR_CONFIG,
                timeout=ImageRules.OCR_TIMEOUT_S,
            )
        except (pytesseract.TesseractNotFoundError, pytesseract.TesseractError, RuntimeError) as error:
            logger.warning("Text recognition is unavailable: %s", type(error).__name__)
            return ""
        return str(text).strip()


def decode_grayscale(content: bytes) -> GrayImage:
    try:
        with Image.open(BytesIO(content)) as image:
            if image.width * image.height > ImageRules.MAX_PIXELS:
                raise DomainValidationError("image_too_large")
            image.thumbnail((ImageRules.MAX_SIDE_PX, ImageRules.MAX_SIDE_PX))
            return np.asarray(ImageOps.exif_transpose(image).convert("L"), dtype=np.uint8)
    except Image.DecompressionBombError as error:
        raise DomainValidationError("image_too_large") from error
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as error:
        raise DomainValidationError("unsupported_file") from error


def enhance(gray: GrayImage) -> GrayImage:
    equalizer = cv2.createCLAHE(ImageRules.CONTRAST_CLIP_LIMIT, ImageRules.CONTRAST_GRID)
    return deskew(np.asarray(equalizer.apply(gray), dtype=np.uint8))


def deskew(gray: GrayImage) -> GrayImage:
    angle = estimate_skew(gray)
    if not ImageRules.MIN_SKEW_DEGREES <= abs(angle) <= ImageRules.MAX_SKEW_DEGREES:
        return gray
    height, width = gray.shape
    rotation = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    rotated = cv2.warpAffine(
        gray, rotation, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )
    return np.asarray(rotated, dtype=np.uint8)


def estimate_skew(gray: GrayImage) -> float:
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    points = cv2.findNonZero(ink)
    if points is None:
        return 0.0
    angle = float(cv2.minAreaRect(points)[-1])
    return (angle + 45) % 90 - 45
