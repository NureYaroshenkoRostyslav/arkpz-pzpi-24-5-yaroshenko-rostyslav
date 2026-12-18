import uuid

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import InstructionRules
from app.core.enums import InstructionLevel, InstructionSection, Locale
from app.core.exceptions import NotFoundError
from app.core.i18n import translate
from app.domain.personalization import (
    DosageOption,
    MatchedRisk,
    PatientFacts,
    age_on,
    assess_risks,
    select_dosage,
)
from app.domain.simplification import TextSimplifier, simplify_section
from app.models import AdaptedInstruction, Drug, HealthProfile, Instruction, User
from app.repositories.drugs import AdaptedInstructionRepository, DrugRepository, InstructionRepository
from app.repositories.users import HealthProfileRepository
from app.resources import load_condition_stems
from app.schemas.drugs import (
    AdaptedInstructionRead,
    AdaptedSection,
    DosageRule,
    HealthWarning,
    PersonalizationRead,
)
from app.services.base import BaseService


class InstructionService(BaseService):
    def __init__(self, session: Session, simplifier: TextSimplifier) -> None:
        super().__init__(session)
        self._drugs = DrugRepository(session)
        self._instructions = InstructionRepository(session)
        self._adapted = AdaptedInstructionRepository(session)
        self._profiles = HealthProfileRepository(session)
        self._simplifier = simplifier

    def get_adapted(
        self,
        user: User,
        drug_id: uuid.UUID,
        language: Locale,
        level: InstructionLevel,
        profile_id: uuid.UUID | None,
    ) -> AdaptedInstructionRead:
        drug = self._drugs.get(drug_id)
        if drug is None:
            raise NotFoundError("drug")
        instruction = self._instructions.get_latest(drug_id, language)
        if instruction is None:
            raise NotFoundError("instruction")
        profile = self._find_profile(user, profile_id)
        adapted = self._get_or_build(instruction, level)
        return AdaptedInstructionRead(
            drug_id=drug_id,
            instruction_id=instruction.id,
            version=instruction.version,
            language=language,
            level=level,
            is_validated=adapted.is_validated,
            sections=[AdaptedSection.model_validate(section) for section in adapted.content["sections"]],
            personalization=None if profile is None else _personalize(drug, instruction, profile),
        )

    def _find_profile(self, user: User, profile_id: uuid.UUID | None) -> HealthProfile | None:
        if profile_id is None:
            return self._profiles.get_primary(user.id)
        profile = self._profiles.get_owned(profile_id, user.id)
        if profile is None:
            raise NotFoundError("health_profile")
        return profile

    def _get_or_build(self, instruction: Instruction, level: InstructionLevel) -> AdaptedInstruction:
        cached = self._adapted.get_cached(instruction.id, level, instruction.language)
        if cached is not None:
            return cached
        adapted = self._build(instruction, level)
        self._adapted.add_if_absent(adapted)
        self._commit()
        return adapted

    def _build(self, instruction: Instruction, level: InstructionLevel) -> AdaptedInstruction:
        wanted = (
            InstructionRules.SHORT_SECTIONS if level is InstructionLevel.SHORT else tuple(InstructionSection)
        )
        sections = [
            simplify_section(section, text, level, instruction.language, self._simplifier)
            for section in wanted
            if (text := getattr(instruction, section.value))
        ]
        return AdaptedInstruction(
            instruction_id=instruction.id,
            level=level,
            language=instruction.language,
            is_validated=all(section.is_validated for section in sections),
            content={
                "sections": [
                    AdaptedSection(
                        section=section.section,
                        title=translate(f"section_{section.section.value}", locale=instruction.language),
                        items=list(section.items),
                        is_official_text=not section.is_validated,
                    ).model_dump(mode="json")
                    for section in sections
                ]
            },
        )


def _personalize(drug: Drug, instruction: Instruction, profile: HealthProfile) -> PersonalizationRead:
    facts = PatientFacts(
        age_years=None if profile.birth_date is None else age_on(profile.birth_date, utc_now().date()),
        weight_kg=profile.weight_kg,
        is_pregnant=profile.is_pregnant,
        conditions=profile.chronic_conditions or "",
        allergies=profile.allergies or "",
    )
    substance_names = [name for item in drug.substances for name in (item.inn_name, item.name_uk)]
    report = assess_risks(instruction.contraindication_tags, substance_names, facts, load_condition_stems())
    rules = [DosageRule.model_validate(rule) for rule in instruction.dosage_rules]
    options = [DosageOption(**rule.model_dump()) for rule in rules]
    return PersonalizationRead(
        profile_id=profile.id,
        warnings=[_to_warning(risk, instruction.language) for risk in report.risks],
        unverified_tags=list(report.unverified_tags),
        dosage=[option.text for option in select_dosage(options, facts)],
    )


def _to_warning(risk: MatchedRisk, language: Locale) -> HealthWarning:
    return HealthWarning(
        tag=risk.tag, message=translate(f"warning_{risk.tag}", {"detail": risk.detail}, language)
    )
