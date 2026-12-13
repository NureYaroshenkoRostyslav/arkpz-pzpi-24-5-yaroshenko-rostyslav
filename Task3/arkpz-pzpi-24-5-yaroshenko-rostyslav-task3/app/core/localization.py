from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.core.constants import Formats
from app.core.enums import UnitSystem


def format_date(value: date) -> str:
    return value.strftime(Formats.DATE)


def format_moment(value: datetime, timezone: str) -> str:
    return value.astimezone(ZoneInfo(timezone)).strftime(Formats.MOMENT)


def format_temperature(value: Decimal, units: UnitSystem) -> str:
    if units is UnitSystem.IMPERIAL:
        converted = value * Formats.FAHRENHEIT_RATIO + Formats.FAHRENHEIT_OFFSET
        return f"{converted:.1f} °F"
    return f"{value:.1f} °C"


def format_temperature_delta(value: Decimal, units: UnitSystem) -> str:
    if units is UnitSystem.IMPERIAL:
        return f"{value * Formats.FAHRENHEIT_RATIO:.1f} °F"
    return f"{value:.1f} °C"
