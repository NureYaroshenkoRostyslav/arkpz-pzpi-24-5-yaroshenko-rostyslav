from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from app.core.constants import AuditAction
from app.models import User
from app.repositories.system import SystemSettingRepository
from app.schemas.settings import SystemConfig
from app.services.audit import AuditService
from app.services.base import BaseService


def load_system_config(session: Session) -> SystemConfig:
    return SystemConfig.model_validate(SystemSettingRepository(session).get_all())


class SystemSettingService(BaseService):
    def __init__(self, session: Session, audit: AuditService) -> None:
        super().__init__(session)
        self._settings = SystemSettingRepository(session)
        self._audit = audit

    def get(self) -> SystemConfig:
        return load_system_config(self._session)

    def update(self, admin: User, config: SystemConfig, ip_address: str | None) -> SystemConfig:
        changes = config.model_dump(mode="json", exclude_unset=True)
        merged = SystemConfig.model_validate(_merge(self.get().model_dump(mode="json"), changes))
        self._settings.save(merged.model_dump(mode="json", include=set(changes)))
        self._audit.record(AuditAction.SETTINGS_UPDATE, "system_setting", None, admin.id, ip_address, changes)
        self._commit()
        return merged


def _merge(current: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    merged = dict(current)
    for name, value in changes.items():
        nested = merged.get(name)
        merged[name] = (
            _merge(nested, value) if isinstance(nested, Mapping) and isinstance(value, Mapping) else value
        )
    return merged
