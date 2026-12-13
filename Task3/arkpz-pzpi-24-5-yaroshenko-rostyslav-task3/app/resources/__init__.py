import json
from functools import lru_cache
from pathlib import Path

from app.core.enums import Locale

_RESOURCE_DIR = Path(__file__).resolve().parent


@lru_cache
def load_glossary() -> dict[Locale, dict[str, str]]:
    raw = json.loads((_RESOURCE_DIR / "glossary.json").read_text(encoding="utf-8"))
    return {Locale(language): terms for language, terms in raw.items()}


@lru_cache
def load_condition_stems() -> dict[str, list[str]]:
    stems: dict[str, list[str]] = json.loads(
        (_RESOURCE_DIR / "condition_stems.json").read_text(encoding="utf-8")
    )
    return stems
