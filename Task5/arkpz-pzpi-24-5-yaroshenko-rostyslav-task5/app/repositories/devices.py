import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload

from app.core.enums import AlertParameter, AlertStatus, DeviceStatus
from app.domain.incidents import Sample
from app.domain.kinetics import TemperaturePoint
from app.models import Alert, Device, ItemPlacement, StorageLocation, Telemetry
from app.repositories.base import OwnedRepository, PageResult, SQLAlchemyRepository


class DeviceRepository(OwnedRepository[Device]):
    model = Device

    def get_by_serial(self, serial_number: str) -> Device | None:
        return self._one_or_none(select(Device).where(Device.serial_number == serial_number))

    def get_by_token_hash(self, token_hash: str) -> Device | None:
        return self._one_or_none(select(Device).where(Device.token_hash == token_hash))

    def list_for_location(self, location_id: uuid.UUID) -> Sequence[Device]:
        stmt = select(Device).where(Device.location_id == location_id).order_by(Device.created_at, Device.id)
        return self._session.scalars(stmt).unique().all()

    def serials_owned(self, owner_id: uuid.UUID) -> list[str]:
        stmt = select(Device.serial_number).where(Device.owner_id == owner_id).order_by(Device.serial_number)
        return list(self._session.scalars(stmt).all())

    def count_owned(self, owner_id: uuid.UUID) -> int:
        stmt = select(func.count()).where(Device.owner_id == owner_id)
        return self._session.scalar(stmt) or 0

    def list_silent_since(self, moment: datetime) -> Sequence[Device]:
        stmt = (
            select(Device)
            .options(joinedload(Device.owner, innerjoin=True))
            .where(Device.status == DeviceStatus.ACTIVE, Device.last_seen_at < moment)
            .order_by(Device.id)
        )
        return self._session.scalars(stmt).unique().all()

    def list_monitored_location_ids(self) -> Sequence[uuid.UUID]:
        stmt = (
            select(Device.location_id)
            .where(Device.location_id.is_not(None), Device.status == DeviceStatus.ACTIVE)
            .distinct()
        )
        return [location_id for location_id in self._session.scalars(stmt) if location_id is not None]


_PARAMETER_COLUMNS = {
    AlertParameter.TEMPERATURE: Telemetry.temperature_c,
    AlertParameter.HUMIDITY: Telemetry.humidity,
    AlertParameter.LIGHT: Telemetry.light_lux,
}


class TelemetryRepository(SQLAlchemyRepository[Telemetry]):
    model = Telemetry

    def samples_since(
        self,
        device_id: uuid.UUID,
        parameter: AlertParameter,
        moment: datetime,
        lookback: int,
        not_before: datetime | None,
    ) -> list[Sample]:
        column = _PARAMETER_COLUMNS[parameter]
        base = select(Telemetry.measured_at, column).where(
            Telemetry.device_id == device_id, column.is_not(None)
        )
        if not_before is not None:
            base = base.where(Telemetry.measured_at >= not_before)
        previous = self._session.execute(
            base.where(Telemetry.measured_at < moment).order_by(Telemetry.measured_at.desc()).limit(lookback)
        ).all()
        current = self._session.execute(
            base.where(Telemetry.measured_at >= moment).order_by(Telemetry.measured_at)
        ).all()
        return [
            Sample(measured_at, value)
            for measured_at, value in (*reversed(previous), *current)
            if value is not None
        ]

    def item_exposure(
        self, item_id: uuid.UUID, date_from: datetime, date_to: datetime
    ) -> list[TemperaturePoint]:
        stmt = (
            select(Telemetry.measured_at, Telemetry.temperature_c)
            .join(ItemPlacement, ItemPlacement.location_id == Telemetry.location_id)
            .where(
                ItemPlacement.cabinet_item_id == item_id,
                Telemetry.measured_at >= ItemPlacement.started_at,
                or_(ItemPlacement.ended_at.is_(None), Telemetry.measured_at < ItemPlacement.ended_at),
                Telemetry.measured_at >= date_from,
                Telemetry.measured_at <= date_to,
            )
            .order_by(Telemetry.measured_at, Telemetry.id)
        )
        return [TemperaturePoint(moment, float(value)) for moment, value in self._session.execute(stmt)]

    def latest_for_location(self, location_id: uuid.UUID) -> Telemetry | None:
        stmt = (
            select(Telemetry)
            .where(Telemetry.location_id == location_id)
            .order_by(Telemetry.measured_at.desc(), Telemetry.id.desc())
            .limit(1)
        )
        return self._session.scalar(stmt)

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

    def list_for_device(
        self, device_id: uuid.UUID, date_from: datetime, date_to: datetime, limit: int
    ) -> Sequence[Telemetry]:
        return self._list_range(Telemetry.device_id == device_id, date_from, date_to, limit)

    def list_for_location(
        self, location_id: uuid.UUID, date_from: datetime, date_to: datetime, limit: int
    ) -> Sequence[Telemetry]:
        return self._list_range(Telemetry.location_id == location_id, date_from, date_to, limit)

    def _list_range(
        self, source: ColumnElement[bool], date_from: datetime, date_to: datetime, limit: int
    ) -> Sequence[Telemetry]:
        stmt = (
            select(Telemetry)
            .where(
                source,
                Telemetry.measured_at >= date_from,
                Telemetry.measured_at < date_to,
            )
            .order_by(Telemetry.measured_at.desc(), Telemetry.id.desc())
            .limit(limit)
        )
        return list(reversed(self._session.scalars(stmt).all()))


class AlertRepository(SQLAlchemyRepository[Alert]):
    model = Alert

    def get_active(self, location_id: uuid.UUID, parameter: AlertParameter) -> Alert | None:
        stmt = select(Alert).where(
            Alert.location_id == location_id,
            Alert.parameter == parameter,
            Alert.status == AlertStatus.ACTIVE,
        )
        return self._one_or_none(stmt)

    def list_overlapping(
        self, location_id: uuid.UUID, device_id: uuid.UUID, parameter: AlertParameter, moment: datetime
    ) -> Sequence[Alert]:
        stmt = (
            select(Alert)
            .where(
                Alert.location_id == location_id,
                Alert.parameter == parameter,
                or_(Alert.device_id == device_id, Alert.device_id.is_(None)),
                or_(Alert.ended_at.is_(None), Alert.ended_at > moment),
            )
            .order_by(Alert.started_at, Alert.id)
        )
        return self._session.scalars(stmt).unique().all()

    def close_for_device(self, device_id: uuid.UUID, now: datetime) -> None:
        self._session.execute(
            update(Alert)
            .where(Alert.device_id == device_id, Alert.status == AlertStatus.ACTIVE)
            .values(status=AlertStatus.CLOSED, ended_at=func.greatest(Alert.started_at, now))
        )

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
