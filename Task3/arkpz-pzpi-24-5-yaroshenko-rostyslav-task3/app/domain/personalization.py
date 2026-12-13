import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.core.constants import InstructionRules
from app.domain.matching import normalize

PREGNANCY_TAG = "pregnancy"
ALLERGY_TAG = "substance_allergy"
CHILDREN_TAG = "children_under"
_CHILDREN_PATTERN = re.compile(rf"^{CHILDREN_TAG}_(\d+)$")


@dataclass(frozen=True, slots=True)
class PatientFacts:
    age_years: int | None = None
    weight_kg: Decimal | None = None
    is_pregnant: bool = False
    conditions: str = ""
    allergies: str = ""


@dataclass(frozen=True, slots=True)
class MatchedRisk:
    tag: str
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class RiskReport:
    risks: tuple[MatchedRisk, ...]
    unverified_tags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DosageOption:
    text: str
    min_age_years: int | None = None
    max_age_years: int | None = None
    min_weight_kg: Decimal | None = None
    max_weight_kg: Decimal | None = None

    def fits(self, facts: PatientFacts) -> bool:
        return _within(facts.age_years, self.min_age_years, self.max_age_years) and _within(
            facts.weight_kg, self.min_weight_kg, self.max_weight_kg
        )


def age_on(birth_date: date, today: date) -> int:
    had_birthday = (today.month, today.day) >= (birth_date.month, birth_date.day)
    return today.year - birth_date.year - (0 if had_birthday else 1)


def assess_risks(
    tags: Iterable[str],
    substances: Iterable[str],
    facts: PatientFacts,
    condition_stems: Mapping[str, Sequence[str]],
) -> RiskReport:
    risks = [
        MatchedRisk(ALLERGY_TAG, substance)
        for substance in substances
        if _mentions_allergen(facts.allergies, substance)
    ]
    unverified: list[str] = []
    health_text = normalize(f"{facts.conditions} {facts.allergies}")
    for tag in tags:
        age_limit = _CHILDREN_PATTERN.match(tag)
        if age_limit:
            if facts.age_years is None:
                unverified.append(tag)
            elif facts.age_years < int(age_limit.group(1)):
                risks.append(MatchedRisk(CHILDREN_TAG, age_limit.group(1)))
        elif tag.startswith(PREGNANCY_TAG):
            if facts.is_pregnant:
                risks.append(MatchedRisk(PREGNANCY_TAG))
        elif tag not in condition_stems:
            unverified.append(tag)
        elif any(normalize(stem) in health_text for stem in condition_stems[tag]):
            risks.append(MatchedRisk(tag))
    return RiskReport(tuple(risks), tuple(unverified))


def select_dosage(options: Iterable[DosageOption], facts: PatientFacts) -> list[DosageOption]:
    return [option for option in options if option.fits(facts)]


def _within[NumberT: (int, Decimal)](
    value: NumberT | None, low: NumberT | None, high: NumberT | None
) -> bool:
    if low is None and high is None:
        return True
    if value is None:
        return False
    return (low is None or value >= low) and (high is None or value < high)


def _mentions_allergen(allergies: str, substance: str) -> bool:
    ignored = {normalize(word) for word in InstructionRules.NON_SPECIFIC_ALLERGENS}
    stems = {
        word[: InstructionRules.ALLERGY_STEM_LENGTH]
        for word in normalize(allergies).split()
        if len(word) >= InstructionRules.ALLERGY_STEM_LENGTH and word not in ignored
    }
    return any(stem in normalize(substance) for stem in stems)
