import uuid
from collections.abc import Sequence

from sqlalchemy import exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.core.constants import RecognitionRules, Search
from app.core.enums import InstructionLevel, Locale
from app.models import (
    ActiveSubstance,
    AdaptedInstruction,
    CabinetItem,
    Drug,
    Instruction,
    Manufacturer,
    drug_substances,
)
from app.repositories.base import PageResult, SQLAlchemyRepository, contains_pattern


class DrugRepository(SQLAlchemyRepository[Drug]):
    model = Drug

    def get_by_barcode(self, barcode: str) -> Drug | None:
        return self._one_or_none(select(Drug).where(Drug.barcode == barcode))

    def search(self, query: str | None, limit: int, offset: int) -> PageResult[Drug]:
        if not query:
            return self._paginate(select(Drug).order_by(Drug.trade_name, Drug.id), limit, offset)

        pattern = contains_pattern(query)
        name_similarity = func.similarity(Drug.trade_name, query)
        substance_match = exists(
            select(drug_substances.c.drug_id)
            .join(ActiveSubstance, ActiveSubstance.id == drug_substances.c.substance_id)
            .where(
                drug_substances.c.drug_id == Drug.id,
                or_(
                    ActiveSubstance.inn_name.ilike(pattern, escape=Search.LIKE_ESCAPE),
                    ActiveSubstance.name_uk.ilike(pattern, escape=Search.LIKE_ESCAPE),
                ),
            )
        )
        stmt = (
            select(Drug)
            .where(
                or_(
                    name_similarity >= Search.TRIGRAM_SIMILARITY_THRESHOLD,
                    Drug.trade_name.ilike(pattern, escape=Search.LIKE_ESCAPE),
                    substance_match,
                )
            )
            .order_by(name_similarity.desc(), Drug.trade_name, Drug.id)
        )
        return self._paginate(stmt, limit, offset)

    def find_similar(self, text: str, limit: int) -> Sequence[Drug]:
        trade_name_similarity = func.word_similarity(Drug.trade_name, text)
        substance_similarity = (
            select(
                func.max(
                    func.greatest(
                        func.word_similarity(ActiveSubstance.inn_name, text),
                        func.word_similarity(ActiveSubstance.name_uk, text),
                    )
                )
            )
            .join(drug_substances, drug_substances.c.substance_id == ActiveSubstance.id)
            .where(drug_substances.c.drug_id == Drug.id)
            .correlate(Drug)
            .scalar_subquery()
        )
        similarity = func.greatest(trade_name_similarity, func.coalesce(substance_similarity, 0))
        stmt = (
            select(Drug)
            .where(similarity >= RecognitionRules.PREFILTER_SIMILARITY)
            .order_by(similarity.desc(), Drug.id)
            .limit(limit)
        )
        return self._session.scalars(stmt).unique().all()

    def find_by_identity(
        self, trade_name: str, dosage_form: str, strength: str | None, manufacturer_id: uuid.UUID | None
    ) -> Drug | None:
        stmt = (
            select(Drug)
            .where(
                Drug.trade_name == trade_name,
                Drug.dosage_form == dosage_form,
                Drug.strength.is_not_distinct_from(strength),
                Drug.manufacturer_id.is_not_distinct_from(manufacturer_id),
            )
            .order_by(Drug.created_at, Drug.id)
            .limit(1)
        )
        return self._session.scalars(stmt).first()

    def list_all(self) -> Sequence[Drug]:
        return self._session.scalars(select(Drug).order_by(Drug.trade_name, Drug.id)).unique().all()

    def is_used_in_cabinets(self, drug_id: uuid.UUID) -> bool:
        return bool(self._session.scalar(select(exists().where(CabinetItem.drug_id == drug_id))))


class ManufacturerRepository(SQLAlchemyRepository[Manufacturer]):
    model = Manufacturer

    def get_by_name(self, name: str) -> Manufacturer | None:
        return self._session.scalar(select(Manufacturer).where(Manufacturer.name == name))

    def list_all(self) -> Sequence[Manufacturer]:
        return self._session.scalars(select(Manufacturer).order_by(Manufacturer.name)).all()


class SubstanceRepository(SQLAlchemyRepository[ActiveSubstance]):
    model = ActiveSubstance

    def get_many(self, ids: Sequence[uuid.UUID]) -> Sequence[ActiveSubstance]:
        if not ids:
            return []
        return self._session.scalars(select(ActiveSubstance).where(ActiveSubstance.id.in_(ids))).all()

    def get_by_inn(self, inn_name: str) -> ActiveSubstance | None:
        return self._session.scalar(
            select(ActiveSubstance).where(func.lower(ActiveSubstance.inn_name) == inn_name.lower())
        )

    def list_all(self) -> Sequence[ActiveSubstance]:
        return self._session.scalars(select(ActiveSubstance).order_by(ActiveSubstance.inn_name)).all()


class InstructionRepository(SQLAlchemyRepository[Instruction]):
    model = Instruction

    def get_latest(self, drug_id: uuid.UUID, language: Locale) -> Instruction | None:
        stmt = (
            select(Instruction)
            .where(Instruction.drug_id == drug_id, Instruction.language == language)
            .order_by(Instruction.version.desc())
            .limit(1)
        )
        return self._session.scalar(stmt)

    def next_version(self, drug_id: uuid.UUID, language: Locale) -> int:
        stmt = select(func.coalesce(func.max(Instruction.version), 0)).where(
            Instruction.drug_id == drug_id, Instruction.language == language
        )
        return int(self._session.scalar(stmt) or 0) + 1


class AdaptedInstructionRepository(SQLAlchemyRepository[AdaptedInstruction]):
    model = AdaptedInstruction

    def get_cached(
        self, instruction_id: uuid.UUID, level: InstructionLevel, language: Locale
    ) -> AdaptedInstruction | None:
        stmt = select(AdaptedInstruction).where(
            AdaptedInstruction.instruction_id == instruction_id,
            AdaptedInstruction.level == level,
            AdaptedInstruction.language == language,
        )
        return self._one_or_none(stmt)

    def add_if_absent(self, entity: AdaptedInstruction) -> None:
        stmt = (
            insert(AdaptedInstruction)
            .values(
                id=uuid.uuid4(),
                instruction_id=entity.instruction_id,
                level=entity.level,
                language=entity.language,
                content=entity.content,
                is_validated=entity.is_validated,
            )
            .on_conflict_do_nothing()
        )
        self._session.execute(stmt)
