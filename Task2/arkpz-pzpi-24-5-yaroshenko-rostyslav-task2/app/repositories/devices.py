import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.enums import AlertStatus
from app.models import Alert, Device, StorageLocation, Telemetry
from app.repositories.base import OwnedRepository, PageResult, SQLAlchemyRepository


class DeviceRepository(OwnedRepository[Device]):
    model = Device

    def get_by_serial(self, serial_number: str) -> Device | None:
        return self._one_or_none(select(Device).where(Device.serial_number == serial_number))

    def get_by_token_hash(self, token_hash: str) -> Device | None:
        return self._one_or_none(select(Device).where(Device.token_hash == token_hash))

    def list_ids_for_location(self, location_id: uuid.UUID) -> Sequence[uuid.UUID]:
        return self._session.scalars(select(Device.id).where(Device.location_id == location_id)).all()


class TelemetryRepository(SQLAlchemyRepository[Telemetry]):
    model = Telemetry

    def insert_ignore_duplicates(self, rows: Sequence[Mapping[str, Any]]) -> int:
        if not rows:
            return 0
        stmt = (
            insert(Telemetry)
            .values(list(rows))
            .on_conflict_do_nothing(index_elements=[Telemetry.device_id, Telemetry.measured_at])
            .returning(Telemetry.id)
        )
        return len(self._session.scalars(stmt).all())

    def list_range(
        self,
        device_ids: Sequence[uuid.UUID],
        date_from: datetime,
        date_to: datetime,
        limit: int,
    ) -> Sequence[Telemetry]:
        if not device_ids:
            return []
        stmt = (
            select(Telemetry)
            .where(
                Telemetry.device_id.in_(device_ids),
                Telemetry.measured_at >= date_from,
                Telemetry.measured_at < date_to,
            )
            .order_by(Telemetry.measured_at.desc(), Telemetry.id.desc())
            .limit(limit)
        )
        return list(reversed(self._session.scalars(stmt).all()))


class AlertRepository(SQLAlchemyRepository[Alert]):
    model = Alert

    def list_owned(
        self, owner_id: uuid.UUID, status: AlertStatus | None, limit: int, offset: int
    ) -> PageResult[Alert]:
        stmt = (
            select(Alert)
            .join(StorageLocation, StorageLocation.id == Alert.location_id)
            .where(StorageLocation.owner_id == owner_id)
            .order_by(Alert.started_at.desc(), Alert.id)
        )
        if status is not None:
            stmt = stmt.where(Alert.status == status)
        return self._paginate(stmt, limit, offset)

    def get_owned(self, alert_id: uuid.UUID, owner_id: uuid.UUID) -> Alert | None:
        stmt = (
            select(Alert)
            .join(StorageLocation, StorageLocation.id == Alert.location_id)
            .where(Alert.id == alert_id, StorageLocation.owner_id == owner_id)
        )
        return self._one_or_none(stmt)
