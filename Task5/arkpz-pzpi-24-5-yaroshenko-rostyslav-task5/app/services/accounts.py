import shutil
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import AuditAction, Pagination
from app.core.enums import UserRole
from app.core.exceptions import AuthenticationError, NotFoundError, PermissionDeniedError
from app.core.security import PasswordHasher
from app.models import User
from app.repositories.base import PageResult
from app.repositories.cabinet import (
    CabinetItemRepository,
    RecognitionRepository,
    ScheduleRepository,
    StorageLocationRepository,
)
from app.repositories.devices import DeviceRepository
from app.repositories.system import CertificateRepository
from app.repositories.users import HealthProfileRepository, NotificationRepository, UserRepository
from app.schemas.accounts import AccountExport
from app.schemas.cabinet import CabinetItemRead, LocationRead, RecognitionRead, ScheduleRead
from app.schemas.devices import DeviceRead
from app.schemas.users import HealthProfileRead, NotificationRead, UserRead
from app.services.audit import AuditService
from app.services.base import BaseService


class AccountService(BaseService):
    def __init__(
        self, session: Session, hasher: PasswordHasher, audit: AuditService, upload_dir: Path
    ) -> None:
        super().__init__(session)
        self._users = UserRepository(session)
        self._profiles = HealthProfileRepository(session)
        self._locations = StorageLocationRepository(session)
        self._items = CabinetItemRepository(session)
        self._schedules = ScheduleRepository(session)
        self._recognitions = RecognitionRepository(session)
        self._devices = DeviceRepository(session)
        self._notifications = NotificationRepository(session)
        self._certificates = CertificateRepository(session)
        self._hasher = hasher
        self._upload_dir = upload_dir
        self._audit = audit

    def export(self, user: User, ip_address: str | None) -> AccountExport:
        exported = AccountExport(
            exported_at=utc_now(),
            user=UserRead.model_validate(user),
            profiles=_collect(
                HealthProfileRead, lambda limit, offset: self._profiles.list_owned(user.id, limit, offset)
            ),
            locations=_collect(
                LocationRead, lambda limit, offset: self._locations.list_owned(user.id, limit, offset)
            ),
            cabinet=_collect(
                CabinetItemRead, lambda limit, offset: self._items.list_owned(user.id, limit, offset)
            ),
            schedules=_collect(
                ScheduleRead,
                lambda limit, offset: self._schedules.list_owned(user.id, False, limit, offset),
            ),
            recognitions=_collect(
                RecognitionRead,
                lambda limit, offset: self._recognitions.list_owned(user.id, limit, offset),
            ),
            devices=_collect(
                DeviceRead, lambda limit, offset: self._devices.list_owned(user.id, limit, offset)
            ),
            notifications=_collect(
                NotificationRead,
                lambda limit, offset: self._notifications.list_for_user(user.id, False, limit, offset),
            ),
        )
        self._audit.record(AuditAction.ACCOUNT_EXPORT, "user", user.id, user.id, ip_address)
        self._commit()
        return exported

    def delete(self, user: User, password: str, ip_address: str | None) -> list[str]:
        if not self._hasher.verify(user.password_hash, password):
            raise AuthenticationError("invalid_credentials")
        if user.role is UserRole.ADMIN:
            raise PermissionDeniedError("admin_self_delete")
        self._audit.record(AuditAction.ACCOUNT_DELETE, "user", user.id, None, ip_address)
        return self._erase(user)

    def delete_by_admin(self, admin: User, user_id: uuid.UUID, ip_address: str | None) -> list[str]:
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError("user")
        if user.id == admin.id:
            raise PermissionDeniedError("cannot_change_self")
        self._audit.record(
            AuditAction.USER_DELETE, "user", user.id, admin.id, ip_address, {"email": user.email}
        )
        return self._erase(user)

    def _erase(self, user: User) -> list[str]:
        directory = self._upload_dir / str(user.id)
        serial_numbers = self._devices.serials_owned(user.id)
        self._certificates.revoke_for_owner(user.id, utc_now())
        self._users.delete(user)
        self._commit()
        shutil.rmtree(directory, ignore_errors=True)
        return serial_numbers


def _collect[SchemaT: BaseModel](
    schema: type[SchemaT], fetch: Callable[[int, int], PageResult[Any]]
) -> list[SchemaT]:
    collected: list[SchemaT] = []
    while True:
        page = fetch(Pagination.MAX_LIMIT, len(collected))
        collected.extend(schema.model_validate(item) for item in page.items)
        if not page.items or len(collected) >= page.total:
            return collected
