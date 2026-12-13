import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog
from app.repositories.base import PageResult
from app.repositories.users import AuditLogRepository


class AuditService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = AuditLogRepository(session)

    def record(
        self,
        action: str,
        entity: str,
        entity_id: Any = None,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self._repository.add(
            AuditLog(
                action=action,
                entity=entity,
                entity_id=None if entity_id is None else str(entity_id),
                user_id=user_id,
                ip_address=ip_address,
                details=details or {},
            )
        )

    def record_now(
        self, action: str, entity: str, entity_id: Any, user_id: uuid.UUID, ip_address: str | None
    ) -> None:
        self.record(action, entity, entity_id, user_id, ip_address)
        self._session.commit()

    def search(
        self, user_id: uuid.UUID | None, action: str | None, limit: int, offset: int
    ) -> PageResult[AuditLog]:
        return self._repository.search(user_id, action, limit, offset)
