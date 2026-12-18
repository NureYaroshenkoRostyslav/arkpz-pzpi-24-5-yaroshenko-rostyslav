import re
import unicodedata
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.core.constants import RecognitionRules
from app.core.enums import RecognitionStatus

_TRANSLITERATION = str.maketrans(
    {
        "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e", "є": "ie", "ж": "zh",
        "з": "z", "и": "y", "і": "i", "ї": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n",
        "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c",
        "ч": "ch", "ш": "sh", "щ": "shch", "ь": "", "ю": "iu", "я": "ia", "ы": "y", "э": "e",
        "ё": "e", "ъ": "", "'": "", "’": "", "ʼ": "",
    }
)  # fmt: skip
_NOT_ALPHANUMERIC = re.compile(r"[^a-z0-9]+")
_UNITS = {
    "мкг": ("mg", 0.001),
    "mcg": ("mg", 0.001),
    "мг": ("mg", 1.0),
    "mg": ("mg", 1.0),
    "г": ("mg", 1000.0),
    "g": ("mg", 1000.0),
    "мл": ("ml", 1.0),
    "ml": ("ml", 1.0),
    "од": ("iu", 1.0),
    "мо": ("iu", 1.0),
    "iu": ("iu", 1.0),
    "%": ("%", 1.0),
}
_QUANTITY = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(" + "|".join(sorted(_UNITS, key=len, reverse=True)) + r")(?![a-zа-яіїєґ])"
)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_EAN13_LENGTH = 13


@dataclass(frozen=True, slots=True)
class DrugReference:
    drug_id: uuid.UUID
    names: tuple[str, ...]
    dosage_form: str
    strength: str | None = None
    manufacturer: str | None = None


@dataclass(frozen=True, slots=True)
class MatchScore:
    drug_id: uuid.UUID
    name: float
    strength: float | None
    form: float
    manufacturer: float | None
    total: float


def is_valid_ean13(code: str) -> bool:
    if len(code) != _EAN13_LENGTH or not code.isdigit():
        return False
    weighted = sum(int(digit) * (3 if index % 2 else 1) for index, digit in enumerate(code))
    return weighted % 10 == 0


def normalize(text: str) -> str:
    lowered = unicodedata.normalize("NFC", text).lower().translate(_TRANSLITERATION)
    return _NOT_ALPHANUMERIC.sub(" ", lowered).strip()


def trigrams(text: str) -> frozenset[str]:
    return frozenset(
        padded[index : index + 3]
        for padded in (f"  {word} " for word in text.split())
        for index in range(len(padded) - 2)
    )


def trigram_similarity(left: str, right: str) -> float:
    left_set, right_set = trigrams(left), trigrams(right)
    union = len(left_set | right_set)
    return len(left_set & right_set) / union if union else 0.0


def best_window_similarity(needle: str, haystack: str) -> float:
    target, words = normalize(needle), normalize(haystack).split()
    if not target or not words:
        return 0.0
    size = len(target.split())
    tolerance = RecognitionRules.WINDOW_TOLERANCE
    best = 0.0
    for length in range(max(1, size - tolerance), size + tolerance + 1):
        for start in range(max(1, len(words) - length + 1)):
            best = max(best, trigram_similarity(target, " ".join(words[start : start + length])))
    return best


def _quantities(text: str) -> frozenset[tuple[float, str]]:
    found = set()
    for value, unit in _QUANTITY.findall(text.lower()):
        canonical, factor = _UNITS[unit]
        found.add((round(float(value.replace(",", ".")) * factor, 6), canonical))
    return frozenset(found)


def _numbers(text: str) -> frozenset[float]:
    return frozenset(float(value.replace(",", ".")) for value in _NUMBER.findall(text))


def strength_similarity(strength: str, text: str) -> float:
    expected = _quantities(strength)
    if expected:
        found_share = len(expected & _quantities(text)) / len(expected)
        if found_share:
            return found_share
    numbers = _numbers(strength)
    if numbers and numbers <= _numbers(text):
        return RecognitionRules.UNIT_MISMATCH_SCORE
    return 0.0


def score_drug(reference: DrugReference, text: str) -> MatchScore:
    name = max((best_window_similarity(candidate, text) for candidate in reference.names), default=0.0)
    form = best_window_similarity(reference.dosage_form, text)
    strength = strength_similarity(reference.strength, text) if reference.strength else None
    manufacturer = best_window_similarity(reference.manufacturer, text) if reference.manufacturer else None
    weighted = [
        (RecognitionRules.NAME_WEIGHT, name),
        (RecognitionRules.STRENGTH_WEIGHT, strength),
        (RecognitionRules.FORM_WEIGHT, form),
        (RecognitionRules.MANUFACTURER_WEIGHT, manufacturer),
    ]
    known = [(weight, score) for weight, score in weighted if score is not None]
    total = sum(weight * score for weight, score in known) / sum(weight for weight, _ in known)
    return MatchScore(reference.drug_id, name, strength, form, manufacturer, total)


def rank_drugs(references: Iterable[DrugReference], text: str) -> list[MatchScore]:
    scores = (score_drug(reference, text) for reference in references)
    relevant = [score for score in scores if score.total >= RecognitionRules.CANDIDATE_SCORE]
    relevant.sort(key=lambda score: score.total, reverse=True)
    return relevant[: RecognitionRules.MAX_CANDIDATES]


def classify(ranked: Sequence[MatchScore]) -> RecognitionStatus:
    if not ranked:
        return RecognitionStatus.FAILED
    best = ranked[0]
    is_unique = len(ranked) == 1 or ranked[1].total < best.total
    if best.total >= RecognitionRules.CONFIDENT_SCORE and is_unique:
        return RecognitionStatus.DONE
    return RecognitionStatus.AMBIGUOUS
