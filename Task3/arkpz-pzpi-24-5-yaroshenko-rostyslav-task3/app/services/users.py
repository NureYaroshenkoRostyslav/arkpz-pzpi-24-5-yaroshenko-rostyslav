import uuid

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import AuditAction
from app.core.enums import UserRole
from app.core.exceptions import AuthenticationError, NotFoundError, PermissionDeniedError
from app.core.security import PasswordHasher
from app.models import HealthProfile, Notification, User
from app.repositories.base import PageResult
from app.repositories.users import (
    HealthProfileRepository,
    NotificationRepository,
    RefreshTokenRepository,
    UserRepository,
)
from app.schemas.users import (
    AdminUserUpdate,
    HealthProfileCreate,
    HealthProfileUpdate,
    PasswordChange,
    UserUpdate,
)
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.intake_planning import IntakePlanner


class UserService(BaseService):
    def __init__(
        self, session: Session, hasher: PasswordHasher, audit: AuditService, planner: IntakePlanner
    ) -> None:
        super().__init__(session)
        self._users = UserRepository(session)
        self._refresh_tokens = RefreshTokenRepository(session)
        self._hasher = hasher
        self._planner = planner
        self._audit = audit

    def update_me(self, user: User, data: UserUpdate) -> User:
        is_moved = data.timezone is not None and data.timezone != user.timezone
        self._apply_changes(user, data)
        if is_moved:
            self._planner.replan_owner(user)
        self._commit()
        return self._refresh(user)

    def change_password(self, user: User, data: PasswordChange) -> None:
        if not self._hasher.verify(user.password_hash, data.current_password):
            raise AuthenticationError("invalid_credentials")
        user.password_hash = self._hasher.hash(data.new_password)
        self._refresh_tokens.revoke_all_for_user(user.id, utc_now())
        self._commit()

    def search(
        self,
        query: str | None,
        role: UserRole | None,
        is_active: bool | None,
        limit: int,
        offset: int,
    ) -> PageResult[User]:
        return self._users.search(query, role, is_active, limit, offset)

    def get(self, user_id: uuid.UUID) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError("user")
        return user

    def admin_update(
        self, admin: User, user_id: uuid.UUID, data: AdminUserUpdate, ip_address: str | None
    ) -> User:
        user = self.get(user_id)
        if user.id == admin.id and (data.role is not None or data.is_active is False):
            raise PermissionDeniedError("cannot_change_self")
        changes = data.model_dump(exclude_unset=True, mode="json")
        self._apply_changes(user, data)
        if data.is_active is False:
            self._refresh_tokens.revoke_all_for_user(user.id, utc_now())
        self._audit.record(AuditAction.USER_UPDATE, "user", user.id, admin.id, ip_address, changes)
        self._commit()
        return self._refresh(user)


class HealthProfileService(BaseService):
    def __init__(self, session: Session, audit: AuditService) -> None:
        super().__init__(session)
        self._users = UserRepository(session)
        self._audit = audit
        self._profiles = HealthProfileRepository(session)

    def list(self, owner: User, limit: int, offset: int) -> PageResult[HealthProfile]:
        return self._profiles.list_owned(owner.id, limit, offset)

    def get(self, owner: User, profile_id: uuid.UUID) -> HealthProfile:
        profile = self._profiles.get_owned(profile_id, owner.id)
        if profile is None:
            raise NotFoundError("health_profile")
        return profile

    def create(self, owner: User, data: HealthProfileCreate) -> HealthProfile:
        profile = self._profiles.add(HealthProfile(owner_id=owner.id, **data.model_dump()))
        self._keep_single_primary(owner, profile)
        self._commit()
        return profile

    def update(self, owner: User, profile_id: uuid.UUID, data: HealthProfileUpdate) -> HealthProfile:
        profile = self.get(owner, profile_id)
        self._apply_changes(profile, data)
        self._keep_single_primary(owner, profile)
        self._commit()
        return self._refresh(profile)

    def delete(self, owner: User, profile_id: uuid.UUID) -> None:
        self._profiles.delete(self.get(owner, profile_id))
        self._commit()

    def assign_caregiver(
        self, owner: User, profile_id: uuid.UUID, email: str, ip_address: str | None
    ) -> HealthProfile:
        profile = self.get(owner, profile_id)
        caregiver = self._users.get_active_caregiver(email)
        if caregiver is None or caregiver.id == owner.id:
            raise NotFoundError("caregiver")
        profile.caregiver_id = caregiver.id
        self._audit.record(
            AuditAction.CAREGIVER_ASSIGN,
            "health_profile",
            profile.id,
            owner.id,
            ip_address,
            {"caregiver_id": str(caregiver.id)},
        )
        self._commit()
        return self._refresh(profile)

    def remove_caregiver(self, owner: User, profile_id: uuid.UUID) -> None:
        self.get(owner, profile_id).caregiver_id = None
        self._commit()

    def _keep_single_primary(self, owner: User, profile: HealthProfile) -> None:
        if profile.is_primary:
            self._profiles.clear_primary(owner.id, profile.id)


class NotificationService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self._notifications = NotificationRepository(session)

    def list(self, user: User, unread_only: bool, limit: int, offset: int) -> PageResult[Notification]:
        return self._notifications.list_for_user(user.id, unread_only, limit, offset)

    def mark_read(self, user: User, notification_id: uuid.UUID) -> Notification:
        notification = self._notifications.get_for_user(notification_id, user.id)
        if notification is None:
            raise NotFoundError("notification")
        notification.is_read = True
        self._commit()
        return notification

    def mark_all_read(self, user: User) -> int:
        updated = self._notifications.mark_all_read(user.id)
        self._commit()
        return updated
