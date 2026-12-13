import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

from sqlalchemy import Select, func, inspect, select
from sqlalchemy.orm import Session

from app.core.constants import Search
from app.db.base import Base

_LIKE_SPECIAL_CHARACTERS = (Search.LIKE_ESCAPE, "%", "_")


def contains_pattern(text: str) -> str:
    for character in _LIKE_SPECIAL_CHARACTERS:
        text = text.replace(character, Search.LIKE_ESCAPE + character)
    return f"%{text}%"


@dataclass(frozen=True, slots=True)
class PageResult[ModelT: Base]:
    items: Sequence[ModelT]
    total: int


class SQLAlchemyRepository[ModelT: Base]:
    model: ClassVar[type[Any]]

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, entity_id: Any) -> ModelT | None:
        return self._session.get(self.model, entity_id)

    def add(self, entity: ModelT) -> ModelT:
        self._session.add(entity)
        self._session.flush()
        return entity

    def delete(self, entity: ModelT) -> None:
        self._session.delete(entity)
        self._session.flush()

    def flush(self) -> None:
        self._session.flush()

    def lock(self, entity: ModelT) -> ModelT:
        primary_key = inspect(self.model).primary_key
        identity = inspect(entity).identity or ()
        conditions = [column == value for column, value in zip(primary_key, identity, strict=True)]
        self._session.execute(select(*primary_key).where(*conditions).with_for_update())
        self._session.refresh(entity)
        return entity

    def _one_or_none(self, stmt: Select[Any]) -> ModelT | None:
        return self._session.scalars(stmt).unique().one_or_none()

    def _paginate(self, stmt: Select[Any], limit: int, offset: int) -> PageResult[ModelT]:
        count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
        total = self._session.scalar(count_stmt) or 0
        items = self._session.scalars(stmt.limit(limit).offset(offset)).unique().all()
        return PageResult(items=items, total=total)


class OwnedRepository[ModelT: Base](SQLAlchemyRepository[ModelT]):
    def get_owned(self, entity_id: uuid.UUID, owner_id: uuid.UUID) -> ModelT | None:
        stmt = select(self.model).where(self.model.id == entity_id, self.model.owner_id == owner_id)
        return self._one_or_none(stmt)

    def list_owned(self, owner_id: uuid.UUID, limit: int, offset: int) -> PageResult[ModelT]:
        stmt = (
            select(self.model)
            .where(self.model.owner_id == owner_id)
            .order_by(self.model.created_at.desc(), self.model.id)
        )
        return self._paginate(stmt, limit, offset)
