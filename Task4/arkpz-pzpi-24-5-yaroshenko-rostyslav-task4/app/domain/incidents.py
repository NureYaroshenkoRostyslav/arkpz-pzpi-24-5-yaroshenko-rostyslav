from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from app.core.constants import MonitoringRules
from app.core.enums import AlertParameter, AlertSeverity


@dataclass(frozen=True, slots=True)
class Sample:
    measured_at: datetime
    value: Decimal


@dataclass(frozen=True, slots=True)
class AllowedRange:
    low: Decimal | None = None
    high: Decimal | None = None

    def deviation(self, value: Decimal) -> Decimal:
        if self.low is not None and value < self.low:
            return self.low - value
        if self.high is not None and value > self.high:
            return value - self.high
        return Decimal(0)


@dataclass(frozen=True, slots=True)
class Episode:
    started_at: datetime
    last_seen_at: datetime
    ended_at: datetime | None
    max_deviation: Decimal
    lowest_value: Decimal | None

    @property
    def duration(self) -> timedelta:
        return (self.ended_at or self.last_seen_at) - self.started_at


def detect_episodes(
    samples: Iterable[Sample], allowed: AllowedRange, ongoing_since: datetime | None = None
) -> list[Episode]:
    episodes: list[Episode] = []
    streak: list[Sample] = []
    for sample in samples:
        if allowed.deviation(sample.value) > 0:
            streak.append(sample)
            continue
        if _is_confirmed(streak, ongoing_since):
            episodes.append(_build_episode(streak, allowed, ongoing_since, ended_at=sample.measured_at))
        streak = []
        ongoing_since = None
    if streak and _is_confirmed(streak, ongoing_since):
        episodes.append(_build_episode(streak, allowed, ongoing_since, ended_at=None))
    return episodes


def classify_severity(parameter: AlertParameter, allowed: AllowedRange, episode: Episode) -> AlertSeverity:
    if episode.duration > MonitoringRules.CRITICAL_DURATION:
        return AlertSeverity.CRITICAL
    if parameter is AlertParameter.TEMPERATURE and (
        episode.max_deviation > MonitoringRules.CRITICAL_DEVIATION_C or _is_frozen(allowed, episode)
    ):
        return AlertSeverity.CRITICAL
    return AlertSeverity.WARNING


def _is_confirmed(streak: Sequence[Sample], ongoing_since: datetime | None) -> bool:
    return ongoing_since is not None or len(streak) >= MonitoringRules.CONSECUTIVE_READINGS


def _build_episode(
    streak: Sequence[Sample],
    allowed: AllowedRange,
    ongoing_since: datetime | None,
    ended_at: datetime | None,
) -> Episode:
    moments = [moment for moment in (ongoing_since, *(s.measured_at for s in streak), ended_at) if moment]
    return Episode(
        started_at=moments[0],
        last_seen_at=streak[-1].measured_at if streak else moments[-1],
        ended_at=ended_at,
        max_deviation=max((allowed.deviation(sample.value) for sample in streak), default=Decimal(0)),
        lowest_value=min((sample.value for sample in streak), default=None),
    )


def _is_frozen(allowed: AllowedRange, episode: Episode) -> bool:
    is_cold_chain = (
        allowed.low is not None
        and allowed.low > MonitoringRules.FREEZING_POINT_C
        and allowed.high is not None
        and allowed.high <= MonitoringRules.COLD_CHAIN_MAX_C
    )
    return (
        is_cold_chain
        and episode.lowest_value is not None
        and episode.lowest_value <= MonitoringRules.FREEZING_POINT_C
    )
