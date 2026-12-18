from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from itertools import product


@dataclass(frozen=True, slots=True)
class StorageRequirement:
    drug_name: str
    temp_min: Decimal | None = None
    temp_max: Decimal | None = None
    humidity_max: int | None = None
    protect_from_light: bool = False


@dataclass(frozen=True, slots=True)
class StorageConflict:
    warmer_drug: str
    colder_drug: str
    required_min: Decimal
    allowed_max: Decimal


@dataclass(frozen=True, slots=True)
class StorageConditions:
    temp_min: Decimal | None = None
    temp_max: Decimal | None = None
    humidity_max: int | None = None
    protect_from_light: bool = False
    conflicts: tuple[StorageConflict, ...] = ()


def intersect_requirements(requirements: Sequence[StorageRequirement]) -> StorageConditions:
    lower_bounds = [(item.temp_min, item.drug_name) for item in requirements if item.temp_min is not None]
    upper_bounds = [(item.temp_max, item.drug_name) for item in requirements if item.temp_max is not None]
    humidity_limits = [item.humidity_max for item in requirements if item.humidity_max is not None]
    conflicts = tuple(
        StorageConflict(warmer_drug=warmer, colder_drug=colder, required_min=low, allowed_max=high)
        for (low, warmer), (high, colder) in product(lower_bounds, upper_bounds)
        if low > high
    )
    has_range = not conflicts
    return StorageConditions(
        temp_min=max((bound for bound, _ in lower_bounds), default=None) if has_range else None,
        temp_max=min((bound for bound, _ in upper_bounds), default=None) if has_range else None,
        humidity_max=min(humidity_limits, default=None),
        protect_from_light=any(item.protect_from_light for item in requirements),
        conflicts=conflicts,
    )
