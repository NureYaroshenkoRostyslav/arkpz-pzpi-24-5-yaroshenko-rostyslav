import uuid
from collections.abc import Sequence

from sqlalchemy import exists, func, or_, select

from app.core.constants import Search
from app.core.enums import Locale
from app.models import ActiveSubstance, CabinetItem, Drug, Instruction, Manufacturer, drug_substances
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
