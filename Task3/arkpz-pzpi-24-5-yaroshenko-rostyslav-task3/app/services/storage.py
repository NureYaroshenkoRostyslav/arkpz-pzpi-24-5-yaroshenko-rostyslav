import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import KineticModel, MonitoringRules
from app.core.enums import ConnectionStatus, DeviceStatus, NotificationKind, StorageRisk
from app.core.exceptions import NotFoundError
from app.core.i18n import translate
from app.core.localization import format_temperature
from app.domain.kinetics import TemperaturePoint, mean_kinetic_temperature, time_above
from app.domain.storage import (
    StorageConditions,
    StorageConflict,
    StorageRequirement,
    intersect_requirements,
)
from app.models import CabinetItem, Device, StorageLocation, User
from app.repositories.cabinet import CabinetItemRepository, StorageLocationRepository
from app.repositories.devices import DeviceRepository, TelemetryRepository
from app.schemas.cabinet import LocationRead
from app.schemas.drugs import DrugSummary
from app.schemas.settings import MonitoringSettings
from app.schemas.storage import (
    ItemRiskRead,
    LocationRiskRead,
    LocationStateRead,
    StorageConditionsRead,
    StorageConflictRead,
)
from app.services.notifications import NotificationPublisher

_HARMFUL_RISKS = frozenset({StorageRisk.REDUCED_EFFICACY, StorageRisk.EXPOSURE_EXHAUSTED})


def offline_after(device: Device, rules: MonitoringSettings) -> timedelta:
    return max(
        timedelta(minutes=rules.offline_after_minutes),
        timedelta(seconds=device.measure_interval_s * MonitoringRules.OFFLINE_MISSED_INTERVALS),
    )


def connection_status(device: Device, rules: MonitoringSettings, now: datetime) -> ConnectionStatus:
    is_online = (
        device.status is DeviceStatus.ACTIVE
        and device.last_seen_at is not None
        and now - device.last_seen_at <= offline_after(device, rules)
    )
    return ConnectionStatus.ONLINE if is_online else ConnectionStatus.OFFLINE


class StorageMonitoringService:
    def __init__(self, session: Session, rules: MonitoringSettings, publisher: NotificationPublisher) -> None:
        self._locations = StorageLocationRepository(session)
        self._items = CabinetItemRepository(session)
        self._devices = DeviceRepository(session)
        self._telemetry = TelemetryRepository(session)
        self._rules = rules
        self._publisher = publisher

    def conditions_for(self, location_id: uuid.UUID) -> StorageConditions:
        return intersect_requirements(
            [
                StorageRequirement(
                    drug_name=item.drug.trade_name,
                    temp_min=item.drug.storage_temp_min,
                    temp_max=item.drug.storage_temp_max,
                    humidity_max=item.drug.storage_humidity_max,
                    protect_from_light=item.drug.protect_from_light,
                )
                for item in self._items.list_active_in_location(location_id)
            ]
        )

    def describe_location(self, owner: User, location_id: uuid.UUID) -> LocationStateRead:
        location = self._get_location(owner, location_id)
        conditions = self.conditions_for(location.id)
        devices = self._devices.list_for_location(location.id)
        now = utc_now()
        statuses = {connection_status(device, self._rules, now) for device in devices}
        latest = self._telemetry.latest_for_location(location.id)
        is_online = ConnectionStatus.ONLINE in statuses
        return LocationStateRead(
            location=LocationRead.model_validate(location),
            connection=ConnectionStatus.ONLINE if is_online else ConnectionStatus.OFFLINE,
            conditions=StorageConditionsRead(
                temperature_min_c=conditions.temp_min,
                temperature_max_c=conditions.temp_max,
                humidity_max=conditions.humidity_max,
                protect_from_light=conditions.protect_from_light,
            ),
            conflicts=[_describe_conflict(conflict) for conflict in conditions.conflicts],
            temperature_c=latest.temperature_c if latest else None,
            humidity=latest.humidity if latest else None,
            measured_at=latest.measured_at if latest else None,
        )

    def assess_location(self, owner: User, location_id: uuid.UUID) -> LocationRiskRead:
        location = self._get_location(owner, location_id)
        now = utc_now()
        return LocationRiskRead(
            location=LocationRead.model_validate(location),
            assessed_at=now,
            items=[risk for _, risk in self._assess_items(location.id, now)],
        )

    def notify_risks(self, now: datetime) -> int:
        return sum(
            self._notify_risk(item, risk, now)
            for location_id in self._devices.list_monitored_location_ids()
            for item, risk in self._assess_items(location_id, now)
            if risk.risk in _HARMFUL_RISKS
        )

    def _notify_risk(self, item: CabinetItem, risk: ItemRiskRead, now: datetime) -> bool:
        owner = item.owner
        period = now.toordinal() // KineticModel.RISK_REMINDER_DAYS
        mkt = max(value for value in (risk.mkt_24h_c, risk.mkt_30d_c) if value is not None)
        return self._publisher.publish(
            owner,
            NotificationKind.STORAGE_RISK,
            f"{item.id}:{risk.risk.value}:{period}",
            drug=item.drug.trade_name,
            mkt=format_temperature(mkt, owner.unit_system),
            advice=translate(f"storage_risk_{risk.risk.value}", locale=owner.locale),
        )

    def _assess_items(self, location_id: uuid.UUID, now: datetime) -> list[tuple[CabinetItem, ItemRiskRead]]:
        items = self._items.list_active_in_location(location_id)
        since = now - KineticModel.LONG_WINDOW
        return [
            (item, _assess_item(item, self._telemetry.item_exposure(item.id, since, now), now))
            for item in items
        ]

    def _get_location(self, owner: User, location_id: uuid.UUID) -> StorageLocation:
        location = self._locations.get_owned(location_id, owner.id)
        if location is None:
            raise NotFoundError("storage_location")
        return location


def _describe_conflict(conflict: StorageConflict) -> StorageConflictRead:
    return StorageConflictRead(
        warmer_drug=conflict.warmer_drug,
        colder_drug=conflict.colder_drug,
        required_min_c=conflict.required_min,
        allowed_max_c=conflict.allowed_max,
        recommendation=translate(
            "storage_conflict", {"first": conflict.warmer_drug, "second": conflict.colder_drug}
        ),
    )


def _assess_item(item: CabinetItem, exposure: Sequence[TemperaturePoint], now: datetime) -> ItemRiskRead:
    last_day = [point for point in exposure if point.measured_at >= now - KineticModel.SHORT_WINDOW]
    mkt_24h, mkt_30d = _rounded_mkt(last_day), _rounded_mkt(exposure)
    limit = item.drug.storage_temp_max
    warm_hours = None if limit is None or not exposure else _hours(time_above(exposure, float(limit)))
    risk = _classify_risk(limit, (mkt_24h, mkt_30d), warm_hours, item.drug.room_temp_hours_max)
    return ItemRiskRead(
        cabinet_item_id=item.id,
        drug=DrugSummary.model_validate(item.drug),
        temperature_max_c=limit,
        mkt_24h_c=mkt_24h,
        mkt_30d_c=mkt_30d,
        hours_above_limit=warm_hours,
        hours_above_limit_allowed=item.drug.room_temp_hours_max,
        risk=risk,
        recommendation=translate(f"storage_risk_{risk.value}"),
    )


def _classify_risk(
    limit: Decimal | None,
    temperatures: Sequence[Decimal | None],
    warm_hours: Decimal | None,
    allowed_hours: int | None,
) -> StorageRisk:
    known = [value for value in temperatures if value is not None]
    if limit is None or not known:
        return StorageRisk.NO_DATA
    if allowed_hours is not None and warm_hours is not None and warm_hours >= allowed_hours:
        return StorageRisk.EXPOSURE_EXHAUSTED
    if max(known) > limit:
        return StorageRisk.REDUCED_EFFICACY
    return StorageRisk.SAFE


def _rounded_mkt(points: Sequence[TemperaturePoint]) -> Decimal | None:
    value = mean_kinetic_temperature([point.celsius for point in points])
    return None if value is None else Decimal(value).quantize(KineticModel.TEMPERATURE_STEP)


def _hours(duration: timedelta) -> Decimal:
    return Decimal(duration / timedelta(hours=1)).quantize(KineticModel.HOURS_STEP)
