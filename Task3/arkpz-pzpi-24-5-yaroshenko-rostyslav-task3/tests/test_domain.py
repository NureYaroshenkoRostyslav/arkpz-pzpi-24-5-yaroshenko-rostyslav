import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.core.enums import (
    AlertParameter,
    AlertSeverity,
    InstructionLevel,
    InstructionSection,
    Locale,
    RecognitionStatus,
)
from app.domain.incidents import AllowedRange, Sample, classify_severity, detect_episodes
from app.domain.intakes import adherence_rate, build_intake_moments, days_of_supply
from app.domain.kinetics import TemperaturePoint, mean_kinetic_temperature, time_above
from app.domain.matching import DrugReference, classify, is_valid_ean13, rank_drugs
from app.domain.personalization import DosageOption, PatientFacts, age_on, assess_risks, select_dosage
from app.domain.simplification import GlossarySimplifier, simplify_section
from app.domain.storage import StorageRequirement, intersect_requirements
from app.resources import load_condition_stems, load_glossary

START = datetime(2027, 3, 1, 12, 0, tzinfo=UTC)
COLD_CHAIN = AllowedRange(Decimal(2), Decimal(8))


def _samples(*values: float, step_minutes: int = 1) -> list[Sample]:
    return [
        Sample(START + timedelta(minutes=index * step_minutes), Decimal(str(value)))
        for index, value in enumerate(values)
    ]


def _drug(name: str, strength: str) -> DrugReference:
    return DrugReference(uuid.uuid4(), (name,), "таблетки", strength, "Дарниця")


def test_ean13_checksum() -> None:
    assert is_valid_ean13("4820000000017")
    assert not is_valid_ean13("4820000000018")
    assert not is_valid_ean13("48200000")


def test_exact_package_text_identifies_single_drug() -> None:
    paracetamol, ibuprofen = _drug("Парацетамол", "500 мг"), _drug("Ібупрофен", "200 мг")

    ranked = rank_drugs([ibuprofen, paracetamol], "ПАРАЦЕТАМОЛ таблетки 500 мг Дарниця")

    assert ranked[0].drug_id == paracetamol.drug_id
    assert ranked[0].total == pytest.approx(1.0)
    assert classify(ranked) is RecognitionStatus.DONE


def test_same_drug_with_unreadable_strength_is_ambiguous() -> None:
    variants = [_drug("Парацетамол", "500 мг"), _drug("Парацетамол", "200 мг")]

    ranked = rank_drugs(variants, "Парацетамол таблетки Дарниця")

    assert len(ranked) == 2
    assert classify(ranked) is RecognitionStatus.AMBIGUOUS


def test_unrelated_text_is_not_matched() -> None:
    ranked = rank_drugs([_drug("Парацетамол", "500 мг")], "Шоколад молочний")

    assert classify(ranked) is RecognitionStatus.FAILED


@pytest.mark.parametrize(
    ("day", "expected_hour"), [(date(2027, 3, 27), 7), (date(2027, 3, 28), 6), (date(2027, 10, 31), 7)]
)
def test_intake_moments_follow_daylight_saving(day: date, expected_hour: int) -> None:
    now = datetime.combine(day, time(0, 0), tzinfo=UTC)

    moments = build_intake_moments([time(9, 0)], day, day, "Europe/Kyiv", now, horizon_days=1)

    assert [moment.hour for moment in moments] == [expected_hour]


@pytest.mark.parametrize(
    ("intake_times", "settled", "expected_hours"),
    [([9, 21], 0, [21]), ([21], 1, []), ([10, 22], 1, [22]), ([9, 21], 2, [])],
)
def test_settled_doses_reduce_plan_for_today(
    intake_times: list[int], settled: int, expected_hours: list[int]
) -> None:
    now = START.replace(hour=9, minute=30)

    moments = build_intake_moments(
        [time(hour) for hour in intake_times], now.date(), now.date(), "UTC", now, 1, settled
    )

    assert [moment.hour for moment in moments] == expected_hours


def test_adherence_and_days_of_supply() -> None:
    assert adherence_rate(2, 3) == Decimal("66.7")
    assert adherence_rate(0, 0) is None
    assert days_of_supply(Decimal(5), Decimal(2)) == Decimal("2.5")
    assert days_of_supply(Decimal(5), Decimal(0)) is None


def test_storage_requirements_are_intersected() -> None:
    conditions = intersect_requirements(
        [
            StorageRequirement("A", Decimal(2), Decimal(25), 60),
            StorageRequirement("B", Decimal(5), Decimal(20), 75, protect_from_light=True),
        ]
    )

    assert (conditions.temp_min, conditions.temp_max) == (Decimal(5), Decimal(20))
    assert conditions.humidity_max == 60
    assert conditions.protect_from_light
    assert not conditions.conflicts


def test_incompatible_storage_requirements_are_reported() -> None:
    conditions = intersect_requirements(
        [
            StorageRequirement("Інсулін", Decimal(2), Decimal(8)),
            StorageRequirement("Сироп", Decimal(15), Decimal(25)),
        ]
    )

    assert conditions.temp_min is None
    assert [(conflict.warmer_drug, conflict.colder_drug) for conflict in conditions.conflicts] == [
        ("Сироп", "Інсулін")
    ]


def test_two_violations_do_not_open_incident() -> None:
    assert detect_episodes(_samples(5, 9, 9, 5), COLD_CHAIN) == []


def test_three_violations_make_closed_episode() -> None:
    episodes = detect_episodes(_samples(5, 9, 9.5, 9, 5), COLD_CHAIN)

    assert len(episodes) == 1
    assert episodes[0].started_at == START + timedelta(minutes=1)
    assert episodes[0].ended_at == START + timedelta(minutes=4)
    assert episodes[0].max_deviation == Decimal("1.5")


@pytest.mark.parametrize(
    ("values", "step_minutes", "expected"),
    [
        ((9, 9, 9), 1, AlertSeverity.WARNING),
        ((10, 10, 10), 15, AlertSeverity.WARNING),
        ((9, 9, 9), 16, AlertSeverity.CRITICAL),
        ((9, 10.1, 9), 1, AlertSeverity.CRITICAL),
        ((1, 0, 1), 1, AlertSeverity.CRITICAL),
    ],
)
def test_incident_severity(values: tuple[float, ...], step_minutes: int, expected: AlertSeverity) -> None:
    episode = detect_episodes(_samples(*values, step_minutes=step_minutes), COLD_CHAIN)[0]

    assert classify_severity(AlertParameter.TEMPERATURE, COLD_CHAIN, episode) is expected


def test_mean_kinetic_temperature() -> None:
    constant = mean_kinetic_temperature([25.0, 25.0])
    variable = mean_kinetic_temperature([20.0, 30.0])

    assert constant == pytest.approx(25.0)
    assert variable is not None
    assert 25.0 < variable < 30.0
    assert mean_kinetic_temperature([]) is None


def test_time_above_ignores_long_gaps() -> None:
    points = [
        TemperaturePoint(START, 10.0),
        TemperaturePoint(START + timedelta(minutes=30), 10.0),
        TemperaturePoint(START + timedelta(hours=10), 5.0),
    ]

    assert time_above(points, 8.0) == timedelta(minutes=90)


def test_simplified_section_explains_terms_and_keeps_numbers() -> None:
    section = simplify_section(
        InstructionSection.CONTRAINDICATIONS,
        "Гіпоглікемія, виразкова хвороба, дитячий вік до 16 років.",
        InstructionLevel.SHORT,
        Locale.UK,
        GlossarySimplifier(load_glossary()),
    )

    assert section.is_validated
    assert len(section.items) == 3
    assert "рівень цукру" in section.items[0]
    assert "16" in section.items[2]


def test_indications_are_not_split_into_fragments() -> None:
    text = "Бактеріальні інфекції дихальних шляхів, сечовивідних шляхів, шкіри."

    section = simplify_section(
        InstructionSection.INDICATIONS,
        text,
        InstructionLevel.SHORT,
        Locale.UK,
        GlossarySimplifier(load_glossary()),
    )

    assert section.items == (text,)


def test_official_text_is_used_when_numbers_are_lost() -> None:
    class LossySimplifier:
        def simplify(self, text: str, language: Locale, split_lists: bool) -> list[str]:
            return ["Приймайте по 2 таблетки"]

    official = "Приймати по 1 таблетці 3 рази на добу."
    section = simplify_section(
        InstructionSection.DOSAGE, official, InstructionLevel.SHORT, Locale.UK, LossySimplifier()
    )

    assert not section.is_validated
    assert section.items == (official,)


def test_health_profile_risks() -> None:
    facts = PatientFacts(age_years=10, conditions="виразка шлунка", allergies="аспірин, парацетамол")

    report = assess_risks(
        ["peptic_ulcer", "children_under_16", "pregnancy", "unknown_tag"],
        ["Парацетамол"],
        facts,
        load_condition_stems(),
    )

    assert [risk.tag for risk in report.risks] == ["substance_allergy", "peptic_ulcer", "children_under"]
    assert report.unverified_tags == ("unknown_tag",)


def test_dosage_is_selected_by_age() -> None:
    options = [
        DosageOption("дитяча", min_age_years=6, max_age_years=12),
        DosageOption("доросла", min_age_years=12),
    ]

    assert [option.text for option in select_dosage(options, PatientFacts(age_years=12))] == ["доросла"]
    assert select_dosage(options, PatientFacts()) == []
    assert age_on(date(2015, 3, 2), date(2027, 3, 1)) == 11
