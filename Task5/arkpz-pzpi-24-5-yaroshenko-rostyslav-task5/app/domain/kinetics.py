import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import pairwise

from app.core.constants import KineticModel

_ENERGY_RATIO_K = KineticModel.ACTIVATION_ENERGY_J_MOL / KineticModel.GAS_CONSTANT_J_MOL_K


@dataclass(frozen=True, slots=True)
class TemperaturePoint:
    measured_at: datetime
    celsius: float


def mean_kinetic_temperature(temperatures_c: Sequence[float]) -> float | None:
    if not temperatures_c:
        return None
    exponents = [-_ENERGY_RATIO_K / (value + KineticModel.KELVIN_OFFSET) for value in temperatures_c]
    peak = max(exponents)
    mean_rate = math.fsum(math.exp(exponent - peak) for exponent in exponents) / len(exponents)
    return _ENERGY_RATIO_K / -(peak + math.log(mean_rate)) - KineticModel.KELVIN_OFFSET


def time_above(points: Sequence[TemperaturePoint], limit_c: float) -> timedelta:
    return sum(
        (
            min(following.measured_at - current.measured_at, KineticModel.MAX_READING_GAP)
            for current, following in pairwise(points)
            if current.celsius > limit_c
        ),
        timedelta(),
    )
