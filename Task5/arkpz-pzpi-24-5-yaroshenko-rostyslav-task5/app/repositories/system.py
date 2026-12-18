import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.constants import CertificateRules, JobSchedule
from app.core.enums import AlertStatus, CertificateKind, DeviceStatus
from app.models import (
    Alert,
    CabinetItem,
    Certificate,
    Device,
    Drug,
    JobState,
    Recognition,
    SystemSetting,
    Telemetry,
    User,
)
from app.repositories.base import PageResult, SQLAlchemyRepository


class SystemSettingRepository(SQLAlchemyRepository[SystemSetting]):
    model = SystemSetting

    def get_all(self) -> dict[str, Any]:
        return {row.key: row.value for row in self._session.scalars(select(SystemSetting))}

    def save(self, values: Mapping[str, Any]) -> None:
        for key, value in values.items():
            stmt = insert(SystemSetting).values(key=key, value=value)
            self._session.execute(
                stmt.on_conflict_do_update(
                    index_elements=[SystemSetting.key],
                    set_={"value": stmt.excluded.value, "updated_at": func.now()},
                )
            )


class JobStateRepository(SQLAlchemyRepository[JobState]):
    model = JobState

    def list_all(self) -> Sequence[JobState]:
        return self._session.scalars(select(JobState).order_by(JobState.name)).all()


class CertificateRepository(SQLAlchemyRepository[Certificate]):
    model = Certificate

    def lock_authority_creation(self) -> None:
        self._session.execute(
            select(func.pg_advisory_xact_lock(JobSchedule.LOCK_NAMESPACE, CertificateRules.LOCK_KEY))
        )

    def get_authority(self, now: datetime) -> Certificate | None:
        stmt = (
            select(Certificate)
            .where(
                Certificate.kind == CertificateKind.AUTHORITY,
                Certificate.revoked_at.is_(None),
                Certificate.not_after > now,
            )
            .order_by(Certificate.not_after.desc())
            .limit(1)
        )
        return self._session.scalar(stmt)

    def search(
        self, kind: CertificateKind | None, active_at: datetime | None, limit: int, offset: int
    ) -> PageResult[Certificate]:
        stmt = select(Certificate).order_by(Certificate.created_at.desc(), Certificate.id)
        if kind is not None:
            stmt = stmt.where(Certificate.kind == kind)
        if active_at is not None:
            stmt = stmt.where(Certificate.revoked_at.is_(None), Certificate.not_after > active_at)
        return self._paginate(stmt, limit, offset)

    def list_revoked(self, now: datetime) -> Sequence[Certificate]:
        stmt = (
            select(Certificate)
            .where(Certificate.revoked_at.is_not(None), Certificate.not_after > now)
            .order_by(Certificate.revoked_at)
        )
        return self._session.scalars(stmt).all()

    def list_expiring(self, now: datetime, expires_before: datetime) -> Sequence[Certificate]:
        stmt = (
            select(Certificate)
            .where(
                Certificate.revoked_at.is_(None),
                Certificate.not_after > now,
                Certificate.not_after <= expires_before,
            )
            .order_by(Certificate.not_after)
        )
        return self._session.scalars(stmt).all()

    def revoke_for_device(self, device_id: uuid.UUID, now: datetime) -> None:
        self._revoke(Certificate.device_id == device_id, now)

    def revoke_for_owner(self, owner_id: uuid.UUID, now: datetime) -> None:
        self._revoke(Certificate.device_id.in_(select(Device.id).where(Device.owner_id == owner_id)), now)

    def _revoke(self, condition: ColumnElement[bool], now: datetime) -> None:
        self._session.execute(
            update(Certificate)
            .where(condition, Certificate.revoked_at.is_(None), Certificate.not_after > now)
            .values(revoked_at=now)
        )


class StatisticsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def users_by_role(self) -> dict[str, int]:
        rows = self._session.execute(select(User.role, func.count()).group_by(User.role))
        return {role.value: count for role, count in rows}

    def blocked_users(self) -> int:
        return self._count(select(func.count()).where(User.is_active.is_(False)))

    def totals(self) -> dict[str, int]:
        models = {"drugs": Drug, "cabinet_items": CabinetItem, "devices": Device, "telemetry": Telemetry}
        return {name: self._count(select(func.count()).select_from(model)) for name, model in models.items()}

    def recognitions_by_status(self) -> dict[str, int]:
        rows = self._session.execute(select(Recognition.status, func.count()).group_by(Recognition.status))
        return {status.value: count for status, count in rows}

    def active_alerts(self) -> int:
        return self._count(select(func.count()).where(Alert.status == AlertStatus.ACTIVE))

    def offline_devices(self, silent_since: datetime) -> int:
        return self._count(
            select(func.count()).where(
                Device.status == DeviceStatus.ACTIVE, Device.last_seen_at < silent_since
            )
        )

    def database_size_bytes(self) -> int:
        return self._count(select(func.pg_database_size(text("current_database()"))))

    def _count(self, stmt: Any) -> int:
        return int(self._session.scalar(stmt) or 0)
