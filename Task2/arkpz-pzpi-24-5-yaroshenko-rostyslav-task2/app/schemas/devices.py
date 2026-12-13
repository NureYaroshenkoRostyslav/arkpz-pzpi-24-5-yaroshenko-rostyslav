import uuid
from datetime import datetime
from decimal import Decimal
from typing import ClassVar

from pydantic import AwareDatetime, BaseModel, Field

from app.core.constants import FieldLength, Validation
from app.core.enums import AlertParameter, AlertSeverity, AlertStatus, DeviceStatus
from app.schemas.cabinet import LocationRead
from app.schemas.common import ORMModel, UpdateModel

MeasureInterval = Field(None, ge=Validation.MEASURE_INTERVAL_MIN_S, le=Validation.MEASURE_INTERVAL_MAX_S)


class DeviceCreate(BaseModel):
    serial_number: str = Field(min_length=1, max_length=FieldLength.SERIAL_NUMBER)
    name: str = Field(min_length=1, max_length=FieldLength.SHORT_NAME)
    location_id: uuid.UUID | None = None


class DeviceUpdate(UpdateModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"location_id"})

    name: str | None = Field(None, min_length=1, max_length=FieldLength.SHORT_NAME)
    location_id: uuid.UUID | None = None
    measure_interval_s: int | None = MeasureInterval
    status: DeviceStatus | None = None


class DeviceRead(ORMModel):
    id: uuid.UUID
    serial_number: str
    name: str
    location: LocationRead | None
    firmware_version: str | None
    status: DeviceStatus
    last_seen_at: datetime | None
    battery_level: int | None
    measure_interval_s: int
    created_at: datetime


class DeviceCredentials(BaseModel):
    device: DeviceRead
    device_token: str


class TelemetryReading(BaseModel):
    measured_at: AwareDatetime
    temperature_c: Decimal = Field(ge=Validation.TEMPERATURE_MIN_C, le=Validation.TEMPERATURE_MAX_C)
    humidity: Decimal | None = Field(None, ge=Validation.PERCENT_MIN, le=Validation.PERCENT_MAX)
    light_lux: Decimal | None = Field(None, ge=0, le=Validation.LIGHT_MAX_LUX)


class TelemetryBatch(BaseModel):
    readings: list[TelemetryReading] = Field(min_length=1, max_length=Validation.TELEMETRY_BATCH_MAX)
    battery_level: int | None = Field(None, ge=Validation.PERCENT_MIN, le=Validation.PERCENT_MAX)
    firmware_version: str | None = Field(None, max_length=FieldLength.FIRMWARE_VERSION)


class DeviceConfig(BaseModel):
    measure_interval_s: int
    temperature_min_c: Decimal | None = None
    temperature_max_c: Decimal | None = None
    humidity_max: int | None = None


class TelemetryIngestResult(BaseModel):
    accepted: int
    duplicates: int
    config: DeviceConfig


class TelemetryRead(ORMModel):
    device_id: uuid.UUID
    measured_at: datetime
    temperature_c: Decimal
    humidity: Decimal | None
    light_lux: Decimal | None


class AlertRead(ORMModel):
    id: uuid.UUID
    location_id: uuid.UUID
    device_id: uuid.UUID | None
    parameter: AlertParameter
    severity: AlertSeverity
    status: AlertStatus
    started_at: datetime
    ended_at: datetime | None
    max_deviation: Decimal | None
    message: str | None
