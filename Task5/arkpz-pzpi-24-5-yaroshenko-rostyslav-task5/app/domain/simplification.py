import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from app.core.constants import InstructionRules
from app.core.enums import InstructionLevel, InstructionSection, Locale

_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-ZА-ЯІЇЄҐ0-9])")
_LIST_SEPARATOR = re.compile(r"[,;]\s+(?![^()]*\))")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


@dataclass(frozen=True, slots=True)
class SimplifiedSection:
    section: InstructionSection
    items: tuple[str, ...]
    is_validated: bool


class TextSimplifier(Protocol):
    def simplify(self, text: str, language: Locale, split_lists: bool) -> list[str]: ...


class GlossarySimplifier:
    def __init__(self, glossary: Mapping[Locale, Mapping[str, str]]) -> None:
        self._patterns = {
            language: [
                (re.compile(rf"\b{re.escape(stem)}\w*", re.IGNORECASE), explanation)
                for stem, explanation in terms.items()
            ]
            for language, terms in glossary.items()
        }

    def simplify(self, text: str, language: Locale, split_lists: bool) -> list[str]:
        sentences = split_sentences(self._explain_terms(text, language))
        if not split_lists:
            return sentences
        return [item for sentence in sentences for item in _split_enumeration(sentence)]

    def _explain_terms(self, text: str, language: Locale) -> str:
        for pattern, explanation in self._patterns.get(language, []):
            match = pattern.search(text)
            if match:
                text = f"{text[: match.end()]} ({explanation}){text[match.end() :]}"
        return text


def split_sentences(text: str) -> list[str]:
    return [sentence.strip() for sentence in _SENTENCE_BOUNDARY.split(text) if sentence.strip()]


def extract_numbers(text: str) -> Counter[str]:
    return Counter(value.replace(",", ".") for value in _NUMBER.findall(text))


def numbers_are_preserved(source: str, items: Sequence[str]) -> bool:
    return extract_numbers(source) == extract_numbers(" ".join(items))


def simplify_section(
    section: InstructionSection,
    text: str,
    level: InstructionLevel,
    language: Locale,
    simplifier: TextSimplifier,
) -> SimplifiedSection:
    source = text
    if level is InstructionLevel.SHORT and section not in InstructionRules.CRITICAL_SECTIONS:
        source = " ".join(split_sentences(text)[: InstructionRules.SHORT_SENTENCES])
    items = simplifier.simplify(source, language, section in InstructionRules.LIST_SECTIONS)
    if items and numbers_are_preserved(source, items):
        return SimplifiedSection(section, tuple(items), is_validated=True)
    return SimplifiedSection(section, (text,), is_validated=False)


def _split_enumeration(sentence: str) -> list[str]:
    parts = _LIST_SEPARATOR.split(sentence.rstrip("."))
    if len(parts) < InstructionRules.LIST_MIN_PARTS:
        return [sentence]
    return [part[:1].upper() + part[1:] for part in (raw.strip() for raw in parts) if part]
