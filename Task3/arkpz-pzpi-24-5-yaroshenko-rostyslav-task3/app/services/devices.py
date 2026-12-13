import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import AuditAction, Pagination
from app.core.enums import AlertStatus, DeviceStatus
from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
    PermissionDeniedError,
)
from app.core.security import generate_secret_token, hash_token
from app.models import Alert, Device, Telemetry, User
from app.repositories.base import PageResult
from app.repositories.cabinet import StorageLocationRepository
from app.repositories.devices import AlertRepository, DeviceRepository, TelemetryRepository
from app.schemas.devices import (
    DeviceConfig,
    DeviceCreate,
    DeviceUpdate,
    TelemetryBatch,
    TelemetryIngestResult,
)
from app.services.audit import AuditService
from app.services.base import BaseService


def _telemetry_window(date_from: datetime | None, date_to: datetime | None) -> tuple[datetime, datetime]:
    end = date_to or utc_now()
    start = date_from or end - timedelta(days=1)
    if start > end:
        raise DomainValidationError("invalid_date_range")
    return start, end


class DeviceService(BaseService):
    def __init__(self, session: Session, audit: AuditService) -> None:
        super().__init__(session)
        self._devices = DeviceRepository(session)
        self._locations = StorageLocationRepository(session)
        self._audit = audit

    def list(self, owner: User, limit: int, offset: int) -> PageResult[Device]:
        return self._devices.list_owned(owner.id, limit, offset)

    def get(self, owner: User, device_id: uuid.UUID) -> Device:
        device = self._devices.get_owned(device_id, owner.id)
        if device is None:
            raise NotFoundError("device")
        return device

    def register(self, owner: User, data: DeviceCreate, ip_address: str | None) -> tuple[Device, str]:
        if self._devices.get_by_serial(data.serial_number):
            raise ConflictError("serial_taken")
        self._ensure_location_owned(owner, data.location_id)
        raw_token = generate_secret_token()
        device = self._devices.add(
            Device(owner_id=owner.id, token_hash=hash_token(raw_token), **data.model_dump())
        )
        self._audit.record(AuditAction.DEVICE_REGISTER, "device", device.id, owner.id, ip_address)
        self._commit()
        return self._refresh(device), raw_token

    def update(self, owner: User, device_id: uuid.UUID, data: DeviceUpdate) -> Device:
        device = self.get(owner, device_id)
        if "location_id" in data.model_fields_set:
            self._ensure_location_owned(owner, data.location_id)
        self._apply_changes(device, data)
        self._commit()
        return self._refresh(device)

    def rotate_token(self, owner: User, device_id: uuid.UUID, ip_address: str | None) -> tuple[Device, str]:
        device = self.get(owner, device_id)
        raw_token = generate_secret_token()
        device.token_hash = hash_token(raw_token)
        self._audit.record(AuditAction.DEVICE_TOKEN_ROTATE, "device", device.id, owner.id, ip_address)
        self._commit()
        return device, raw_token

    def delete(self, owner: User, device_id: uuid.UUID) -> None:
        self._devices.delete(self.get(owner, device_id))
        self._commit()

    def authenticate(self, raw_token: str) -> Device:
        device = self._devices.get_by_token_hash(hash_token(raw_token))
        if device is None:
            raise AuthenticationError("invalid_device_token")
        if device.status is not DeviceStatus.ACTIVE or not device.owner.is_active:
            raise PermissionDeniedError("device_inactive")
        return device

    def _ensure_location_owned(self, owner: User, location_id: uuid.UUID | None) -> None:
        if location_id is not None and self._locations.get_owned(location_id, owner.id) is None:
            raise NotFoundError("storage_location")


class TelemetryService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self._telemetry = TelemetryRepository(session)
        self._devices = DeviceRepository(session)
        self._locations = StorageLocationRepository(session)
        self._alerts = AlertRepository(session)

    def ingest(self, device: Device, batch: TelemetryBatch) -> TelemetryIngestResult:
        rows = [{"device_id": device.id, **reading.model_dump()} for reading in batch.readings]
        accepted = self._telemetry.insert_ignore_duplicates(rows)
        device.last_seen_at = utc_now()
        if batch.battery_level is not None:
            device.battery_level = batch.battery_level
        if batch.firmware_version is not None:
            device.firmware_version = batch.firmware_version
        self._commit()
        return TelemetryIngestResult(
            accepted=accepted,
            duplicates=len(rows) - accepted,
            config=DeviceConfig(measure_interval_s=device.measure_interval_s),
        )

    def list_for_location(
        self,
        owner: User,
        location_id: uuid.UUID,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> Sequence[Telemetry]:
        if self._locations.get_owned(location_id, owner.id) is None:
            raise NotFoundError("storage_location")
        start, end = _telemetry_window(date_from, date_to)
        device_ids = self._devices.list_ids_for_location(location_id)
        return self._telemetry.list_range(device_ids, start, end, Pagination.TELEMETRY_MAX_POINTS)

    def list_for_device(
        self,
        owner: User,
        device_id: uuid.UUID,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> Sequence[Telemetry]:
        if self._devices.get_owned(device_id, owner.id) is None:
            raise NotFoundError("device")
        start, end = _telemetry_window(date_from, date_to)
        return self._telemetry.list_range([device_id], start, end, Pagination.TELEMETRY_MAX_POINTS)

    def list_alerts(
        self, owner: User, status: AlertStatus | None, limit: int, offset: int
    ) -> PageResult[Alert]:
        return self._alerts.list_owned(owner.id, status, limit, offset)

    def get_alert(self, owner: User, alert_id: uuid.UUID) -> Alert:
        alert = self._alerts.get_owned(alert_id, owner.id)
        if alert is None:
            raise NotFoundError("alert")
        return alert
