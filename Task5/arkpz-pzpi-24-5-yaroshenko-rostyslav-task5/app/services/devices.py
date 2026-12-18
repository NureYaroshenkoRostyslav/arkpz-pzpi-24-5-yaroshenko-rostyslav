import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import AuditAction, Pagination, Validation
from app.core.enums import AlertStatus, DeviceStatus, NotificationKind
from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
    PermissionDeniedError,
)
from app.core.localization import format_moment
from app.core.security import generate_secret_token, hash_token
from app.domain.storage import StorageConditions
from app.models import Alert, Device, Telemetry, User
from app.repositories.base import PageResult
from app.repositories.cabinet import StorageLocationRepository
from app.repositories.devices import AlertRepository, DeviceRepository, TelemetryRepository
from app.repositories.system import CertificateRepository
from app.schemas.devices import (
    DeviceConfig,
    DeviceCreate,
    DeviceStatusMessage,
    DeviceUpdate,
    TelemetryBatch,
    TelemetryIngestResult,
)
from app.schemas.settings import MonitoringSettings
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.incidents import IncidentService
from app.services.notifications import NotificationPublisher
from app.services.quotas import QuotaService
from app.services.storage import StorageMonitoringService, offline_after


def _telemetry_window(date_from: datetime | None, date_to: datetime | None) -> tuple[datetime, datetime]:
    end = date_to or utc_now()
    start = date_from or end - timedelta(days=1)
    if start > end:
        raise DomainValidationError("invalid_date_range")
    return start, end


def _location_at(device: Device, moment: datetime) -> uuid.UUID | None:
    if device.location_since is not None and moment < device.location_since:
        return None
    return device.location_id


def _config_for(device: Device, conditions: StorageConditions | None) -> DeviceConfig:
    if conditions is None:
        return DeviceConfig(measure_interval_s=device.measure_interval_s)
    return DeviceConfig(
        measure_interval_s=device.measure_interval_s,
        temperature_min_c=conditions.temp_min,
        temperature_max_c=conditions.temp_max,
        humidity_max=conditions.humidity_max,
    )


class DeviceService(BaseService):
    def __init__(self, session: Session, audit: AuditService, quotas: QuotaService) -> None:
        super().__init__(session)
        self._alerts = AlertRepository(session)
        self._certificates = CertificateRepository(session)
        self._quotas = quotas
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
        self._quotas.ensure_can_add_device(owner)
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
        is_moved = "location_id" in data.model_fields_set and data.location_id != device.location_id
        if is_moved or data.status is DeviceStatus.INACTIVE:
            self._alerts.close_for_device(device.id, utc_now())
        self._apply_changes(device, data)
        if is_moved:
            device.location_since = utc_now()
        self._commit()
        return self._refresh(device)

    def rotate_token(self, owner: User, device_id: uuid.UUID, ip_address: str | None) -> tuple[Device, str]:
        device = self.get(owner, device_id)
        raw_token = generate_secret_token()
        device.token_hash = hash_token(raw_token)
        self._audit.record(AuditAction.DEVICE_TOKEN_ROTATE, "device", device.id, owner.id, ip_address)
        self._commit()
        return device, raw_token

    def delete(self, owner: User, device_id: uuid.UUID) -> str:
        device = self.get(owner, device_id)
        serial_number = device.serial_number
        now = utc_now()
        self._alerts.close_for_device(device.id, now)
        self._certificates.revoke_for_device(device.id, now)
        self._devices.delete(device)
        self._commit()
        return serial_number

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
    def __init__(
        self,
        session: Session,
        rules: MonitoringSettings,
        storage: StorageMonitoringService,
        incidents: IncidentService,
        publisher: NotificationPublisher,
    ) -> None:
        super().__init__(session)
        self._rules = rules
        self._storage = storage
        self._incidents = incidents
        self._publisher = publisher
        self._telemetry = TelemetryRepository(session)
        self._devices = DeviceRepository(session)
        self._locations = StorageLocationRepository(session)
        self._alerts = AlertRepository(session)

    def ingest(self, device: Device, batch: TelemetryBatch) -> TelemetryIngestResult:
        now = utc_now()
        if any(reading.measured_at > now + Validation.CLOCK_SKEW for reading in batch.readings):
            raise DomainValidationError("reading_from_future")
        rows = [
            {
                "device_id": device.id,
                "location_id": _location_at(device, reading.measured_at),
                **reading.model_dump(),
            }
            for reading in batch.readings
        ]
        accepted = self._telemetry.insert_ignore_duplicates(rows)
        self._touch(device, now, batch.battery_level, batch.firmware_version)
        conditions = self._storage.conditions_for(device.location.id) if device.location is not None else None
        if device.location is not None and conditions is not None and accepted:
            earliest = min(reading.measured_at for reading in batch.readings)
            self._incidents.process(device, device.location, conditions, earliest)
        self._commit()
        return TelemetryIngestResult(
            accepted=accepted,
            duplicates=len(rows) - accepted,
            config=_config_for(device, conditions),
        )

    def record_status(self, device: Device, status: DeviceStatusMessage) -> None:
        self._touch(device, utc_now(), status.battery_level, status.firmware_version)
        self._commit()

    def device_config(self, device: Device) -> DeviceConfig:
        if device.location is None:
            return _config_for(device, None)
        return _config_for(device, self._storage.conditions_for(device.location.id))

    def _touch(
        self, device: Device, now: datetime, battery_level: int | None, firmware_version: str | None
    ) -> None:
        device.last_seen_at = now
        if battery_level is not None:
            self._update_battery(device, battery_level)
        if firmware_version is not None:
            device.firmware_version = firmware_version

    def _update_battery(self, device: Device, level: int) -> None:
        threshold = self._rules.low_battery_percent
        was_low = device.battery_level is not None and device.battery_level < threshold
        device.battery_level = level
        if level < threshold and not was_low:
            self._publisher.publish(
                device.owner, NotificationKind.LOW_BATTERY, device=device.name, level=level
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
        return self._telemetry.list_for_location(location_id, start, end, Pagination.TELEMETRY_MAX_POINTS)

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
        return self._telemetry.list_for_device(device_id, start, end, Pagination.TELEMETRY_MAX_POINTS)

    def list_alerts(
        self, owner: User, status: AlertStatus | None, limit: int, offset: int
    ) -> PageResult[Alert]:
        return self._alerts.list_owned(owner.id, status, limit, offset)

    def get_alert(self, owner: User, alert_id: uuid.UUID) -> Alert:
        alert = self._alerts.get_owned(alert_id, owner.id)
        if alert is None:
            raise NotFoundError("alert")
        return alert


class DeviceMonitor:
    def __init__(self, session: Session, rules: MonitoringSettings, publisher: NotificationPublisher) -> None:
        self._devices = DeviceRepository(session)
        self._rules = rules
        self._publisher = publisher

    def notify_offline(self, now: datetime) -> int:
        silent_since = now - timedelta(minutes=self._rules.offline_after_minutes)
        return sum(
            self._notify(device, device.last_seen_at)
            for device in self._devices.list_silent_since(silent_since)
            if device.last_seen_at is not None
            and now - device.last_seen_at > offline_after(device, self._rules)
        )

    def _notify(self, device: Device, last_seen_at: datetime) -> bool:
        owner = device.owner
        return self._publisher.publish(
            owner,
            NotificationKind.DEVICE_OFFLINE,
            f"{device.id}:{last_seen_at.isoformat()}",
            device=device.name,
            moment=format_moment(last_seen_at, owner.timezone),
        )
