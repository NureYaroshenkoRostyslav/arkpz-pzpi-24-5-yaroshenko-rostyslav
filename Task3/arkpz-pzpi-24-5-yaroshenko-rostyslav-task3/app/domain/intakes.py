from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from app.core.constants import IntakeRules


def build_intake_moments(
    intake_times: Sequence[time],
    start_date: date,
    end_date: date | None,
    timezone: str,
    now: datetime,
    horizon_days: int,
    settled_today: int = 0,
) -> list[datetime]:
    zone = ZoneInfo(timezone)
    today_local = now.astimezone(zone).date()
    first_day = max(start_date, today_local)
    last_day = today_local + timedelta(days=horizon_days)
    if end_date is not None:
        last_day = min(last_day, end_date)

    moments: list[datetime] = []
    day = first_day
    while day <= last_day:
        planned = sorted(datetime.combine(day, value, tzinfo=zone).astimezone(UTC) for value in intake_times)
        upcoming = [moment for moment in planned if moment > now]
        if day == today_local:
            remaining = max(len(planned) - settled_today, 0)
            upcoming = upcoming[max(len(upcoming) - remaining, 0) :]
        moments.extend(upcoming)
        day += timedelta(days=1)
    return moments


def local_day_bounds(now: datetime, timezone: str) -> tuple[datetime, datetime]:
    zone = ZoneInfo(timezone)
    today = now.astimezone(zone).date()
    start, end = (datetime.combine(today + timedelta(days=shift), time.min, tzinfo=zone) for shift in (0, 1))
    return start.astimezone(UTC), end.astimezone(UTC)


def adherence_rate(taken: int, planned: int) -> Decimal | None:
    if planned == 0:
        return None
    return (Decimal(taken) * 100 / Decimal(planned)).quantize(
        IntakeRules.PERCENT_STEP, rounding=ROUND_HALF_UP
    )


def days_of_supply(quantity: Decimal, daily_dose: Decimal) -> Decimal | None:
    return None if daily_dose <= 0 else quantity / daily_dose
