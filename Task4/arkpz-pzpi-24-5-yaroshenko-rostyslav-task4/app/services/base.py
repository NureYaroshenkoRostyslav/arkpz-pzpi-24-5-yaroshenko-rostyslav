from typing import Any, TypeVar

from pydantic import BaseModel
from sqlalchemy.orm import Session

EntityT = TypeVar("EntityT")


class BaseService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _commit(self) -> None:
        self._session.commit()

    def _refresh(self, entity: EntityT) -> EntityT:
        self._session.refresh(entity)
        return entity

    @staticmethod
    def _apply_changes(entity: Any, changes: BaseModel, exclude: set[str] | None = None) -> None:
        for field, value in changes.model_dump(exclude_unset=True, exclude=exclude).items():
            setattr(entity, field, value)
