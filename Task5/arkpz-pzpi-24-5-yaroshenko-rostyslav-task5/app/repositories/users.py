import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.constants import Search
from app.core.enums import UserRole
from app.models import AuditLog, HealthProfile, Notification, RefreshToken, User
from app.repositories.base import OwnedRepository, PageResult, SQLAlchemyRepository, contains_pattern


class UserRepository(SQLAlchemyRepository[User]):
    model = User

    def get_by_email(self, email: str) -> User | None:
        return self._session.scalar(select(User).where(User.email == email.lower()))

    def search(
        self,
        query: str | None,
        role: UserRole | None,
        is_active: bool | None,
        limit: int,
        offset: int,
    ) -> PageResult[User]:
        stmt = select(User).order_by(User.created_at.desc(), User.id)
        if query:
            pattern = contains_pattern(query)
            stmt = stmt.where(
                or_(
                    User.email.ilike(pattern, escape=Search.LIKE_ESCAPE),
                    User.full_name.ilike(pattern, escape=Search.LIKE_ESCAPE),
                )
            )
        if role is not None:
            stmt = stmt.where(User.role == role)
        if is_active is not None:
            stmt = stmt.where(User.is_active.is_(is_active))
        return self._paginate(stmt, limit, offset)

    def get_active_caregiver(self, email: str) -> User | None:
        stmt = select(User).where(
            User.email == email.lower(), User.role == UserRole.CAREGIVER, User.is_active.is_(True)
        )
        return self._session.scalar(stmt)

    def list_active_admins(self) -> Sequence[User]:
        stmt = select(User).where(User.role == UserRole.ADMIN, User.is_active.is_(True)).order_by(User.id)
        return self._session.scalars(stmt).all()


class RefreshTokenRepository(SQLAlchemyRepository[RefreshToken]):
    model = RefreshToken

    def get_active(self, token_hash: str, now: datetime) -> RefreshToken | None:
        stmt = (
            select(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .with_for_update()
        )
        return self._session.scalar(stmt)

    def revoke_all_for_user(self, user_id: uuid.UUID, now: datetime) -> None:
        self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )


class HealthProfileRepository(OwnedRepository[HealthProfile]):
    model = HealthProfile

    def get_primary(self, owner_id: uuid.UUID) -> HealthProfile | None:
        stmt = (
            select(HealthProfile)
            .where(HealthProfile.owner_id == owner_id, HealthProfile.is_primary.is_(True))
            .order_by(HealthProfile.created_at, HealthProfile.id)
            .limit(1)
        )
        return self._session.scalar(stmt)

    def clear_primary(self, owner_id: uuid.UUID, keep_id: uuid.UUID) -> None:
        self._session.execute(
            update(HealthProfile)
            .where(HealthProfile.owner_id == owner_id, HealthProfile.id != keep_id)
            .values(is_primary=False)
        )


class NotificationRepository(SQLAlchemyRepository[Notification]):
    model = Notification

    def add_once(self, notification: Notification) -> bool:
        stmt = (
            insert(Notification)
            .values(
                id=uuid.uuid4(),
                user_id=notification.user_id,
                kind=notification.kind,
                title=notification.title,
                body=notification.body,
                is_read=False,
                dedupe_key=notification.dedupe_key,
            )
            .on_conflict_do_nothing(index_elements=[Notification.user_id, Notification.dedupe_key])
            .returning(Notification.id)
        )
        return self._session.scalar(stmt) is not None

    def list_for_user(
        self, user_id: uuid.UUID, unread_only: bool, limit: int, offset: int
    ) -> PageResult[Notification]:
        stmt = (
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc(), Notification.id)
        )
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        return self._paginate(stmt, limit, offset)

    def get_for_user(self, notification_id: uuid.UUID, user_id: uuid.UUID) -> Notification | None:
        stmt = select(Notification).where(Notification.id == notification_id, Notification.user_id == user_id)
        return self._one_or_none(stmt)

    def mark_all_read(self, user_id: uuid.UUID) -> int:
        stmt = (
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True)
            .returning(Notification.id)
        )
        return len(self._session.scalars(stmt).all())


class AuditLogRepository(SQLAlchemyRepository[AuditLog]):
    model = AuditLog

    def search(
        self, user_id: uuid.UUID | None, action: str | None, limit: int, offset: int
    ) -> PageResult[AuditLog]:
        stmt = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        if user_id is not None:
            stmt = stmt.where(AuditLog.user_id == user_id)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        return self._paginate(stmt, limit, offset)
