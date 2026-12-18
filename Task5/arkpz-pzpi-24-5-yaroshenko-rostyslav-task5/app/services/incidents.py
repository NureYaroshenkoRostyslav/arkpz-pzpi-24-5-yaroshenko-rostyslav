import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.constants import MonitoringRules
from app.core.enums import AlertParameter, AlertSeverity, AlertStatus, NotificationKind
from app.core.i18n import translate
from app.core.localization import format_moment, format_temperature_delta
from app.domain.incidents import AllowedRange, Episode, classify_severity, detect_episodes
from app.domain.storage import StorageConditions
from app.models import Alert, Device, StorageLocation, User
from app.repositories.cabinet import StorageLocationRepository
from app.repositories.devices import AlertRepository, TelemetryRepository
from app.schemas.settings import MonitoringSettings
from app.services.notifications import NotificationPublisher


class IncidentService:
    def __init__(self, session: Session, rules: MonitoringSettings, publisher: NotificationPublisher) -> None:
        self._alerts = AlertRepository(session)
        self._telemetry = TelemetryRepository(session)
        self._locations = StorageLocationRepository(session)
        self._rules = rules
        self._publisher = publisher

    def process(
        self, device: Device, location: StorageLocation, conditions: StorageConditions, since: datetime
    ) -> None:
        self._locations.lock(location)
        for parameter, allowed in self._allowed_ranges(conditions).items():
            self._process_parameter(device, location, parameter, allowed, since)

    def _allowed_ranges(self, conditions: StorageConditions) -> dict[AlertParameter, AllowedRange]:
        humidity = conditions.humidity_max
        light_limit = Decimal(self._rules.light_limit_lux) if conditions.protect_from_light else None
        return {
            AlertParameter.TEMPERATURE: AllowedRange(conditions.temp_min, conditions.temp_max),
            AlertParameter.HUMIDITY: AllowedRange(high=None if humidity is None else Decimal(humidity)),
            AlertParameter.LIGHT: AllowedRange(high=light_limit),
        }

    def _process_parameter(
        self,
        device: Device,
        location: StorageLocation,
        parameter: AlertParameter,
        allowed: AllowedRange,
        since: datetime,
    ) -> None:
        if self._is_reported_by_other_device(device.id, location.id, parameter):
            return
        samples = self._telemetry.samples_since(
            device.id,
            parameter,
            since,
            lookback=MonitoringRules.CONSECUTIVE_READINGS - 1,
            not_before=device.location_since,
        )
        if not samples:
            return
        window_start = samples[0].measured_at
        known = list(self._alerts.list_overlapping(location.id, device.id, parameter, window_start))
        ongoing_since = next((alert.started_at for alert in known if alert.started_at <= window_start), None)
        for episode in detect_episodes(samples, allowed, ongoing_since):
            alert = _take_matching(known, episode)
            if alert is None:
                self._open(device, location, parameter, allowed, episode)
            else:
                self._update(device, location, alert, allowed, episode)
        for stale in known:
            if stale.status is AlertStatus.ACTIVE:
                self._close(device, location, stale, samples[-1].measured_at)

    def _is_reported_by_other_device(
        self, device_id: uuid.UUID, location_id: uuid.UUID, parameter: AlertParameter
    ) -> bool:
        active = self._alerts.get_active(location_id, parameter)
        return active is not None and active.device_id not in {None, device_id}

    def _open(
        self,
        device: Device,
        location: StorageLocation,
        parameter: AlertParameter,
        allowed: AllowedRange,
        episode: Episode,
    ) -> None:
        is_active = episode.ended_at is None
        alert = Alert(
            location_id=location.id,
            device_id=device.id,
            parameter=parameter,
            severity=classify_severity(parameter, allowed, episode),
            status=AlertStatus.ACTIVE if is_active else AlertStatus.CLOSED,
            started_at=episode.started_at,
            ended_at=episode.ended_at,
            max_deviation=episode.max_deviation,
        )
        alert.message = _describe(device.owner, alert)
        self._alerts.add(alert)
        kind = NotificationKind.INCIDENT_OPENED if is_active else NotificationKind.INCIDENT_CLOSED
        self._notify(device, location, alert, kind)

    def _update(
        self,
        device: Device,
        location: StorageLocation,
        alert: Alert,
        allowed: AllowedRange,
        episode: Episode,
    ) -> None:
        was_active, previous_severity = alert.status is AlertStatus.ACTIVE, alert.severity
        alert.device_id = device.id
        alert.started_at = min(alert.started_at, episode.started_at)
        alert.max_deviation = max(alert.max_deviation or Decimal(0), episode.max_deviation)
        if classify_severity(alert.parameter, allowed, episode) is AlertSeverity.CRITICAL:
            alert.severity = AlertSeverity.CRITICAL
        alert.message = _describe(device.owner, alert)
        if episode.ended_at is None:
            if alert.severity is not previous_severity:
                self._notify(device, location, alert, NotificationKind.INCIDENT_OPENED)
        elif was_active:
            self._close(device, location, alert, episode.ended_at)
        else:
            alert.ended_at = episode.ended_at
        self._alerts.flush()

    def _close(self, device: Device, location: StorageLocation, alert: Alert, moment: datetime) -> None:
        alert.status = AlertStatus.CLOSED
        alert.ended_at = max(alert.started_at, moment)
        self._alerts.flush()
        self._notify(device, location, alert, NotificationKind.INCIDENT_CLOSED)

    def _notify(
        self, device: Device, location: StorageLocation, alert: Alert, kind: NotificationKind
    ) -> None:
        owner = device.owner
        ended_at = alert.ended_at or alert.started_at
        self._publisher.publish(
            owner,
            kind,
            f"{alert.id}:{alert.severity.value}",
            location=location.name,
            severity=translate(f"severity_{alert.severity.value}", locale=owner.locale),
            description=alert.message,
            started=format_moment(alert.started_at, owner.timezone),
            minutes=round((ended_at - alert.started_at).total_seconds() / 60),
        )


def _describe(owner: User, alert: Alert) -> str:
    deviation = alert.max_deviation or Decimal(0)
    formatted = {
        AlertParameter.TEMPERATURE: format_temperature_delta(deviation, owner.unit_system),
        AlertParameter.HUMIDITY: f"{deviation:.1f} %",
        AlertParameter.LIGHT: f"{deviation:.0f} lx",
    }[alert.parameter]
    return translate(f"incident_{alert.parameter.value}", {"deviation": formatted}, owner.locale)


def _take_matching(alerts: list[Alert], episode: Episode) -> Alert | None:
    episode_end = episode.ended_at or episode.last_seen_at
    for alert in alerts:
        if alert.started_at <= episode_end and (
            alert.ended_at is None or alert.ended_at >= episode.started_at
        ):
            alerts.remove(alert)
            return alert
    return None
