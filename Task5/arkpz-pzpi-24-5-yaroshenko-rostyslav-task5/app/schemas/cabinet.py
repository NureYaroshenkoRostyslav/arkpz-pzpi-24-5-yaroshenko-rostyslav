import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, Field, model_validator

from app.core.constants import Amount, FieldLength, Validation
from app.core.enums import CabinetItemStatus, IntakeStatus, LocationKind, RecognitionStatus
from app.schemas.common import ORMModel, UpdateModel
from app.schemas.drugs import DrugSummary


def _require_local_time(value: time) -> time:
    if value.tzinfo is not None:
        raise ValueError("Intake time must be a local time without a UTC offset")
    return value


LocalTime = Annotated[time, AfterValidator(_require_local_time)]
Quantity = Annotated[
    Decimal, Field(ge=0, max_digits=Amount.QUANTITY_DIGITS, decimal_places=Amount.DECIMAL_PLACES)
]
DoseAmount = Annotated[
    Decimal, Field(gt=0, max_digits=Amount.DOSE_DIGITS, decimal_places=Amount.DECIMAL_PLACES)
]
IntakeTimes = Annotated[list[LocalTime], Field(min_length=1, max_length=Validation.INTAKE_TIMES_MAX)]


class LocationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=FieldLength.SHORT_NAME)
    kind: LocationKind = LocationKind.CABINET


class LocationUpdate(UpdateModel):
    name: str | None = Field(None, min_length=1, max_length=FieldLength.SHORT_NAME)
    kind: LocationKind | None = None


class LocationRead(LocationCreate, ORMModel):
    id: uuid.UUID
    created_at: datetime


class CabinetItemCreate(BaseModel):
    drug_id: uuid.UUID
    profile_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    quantity: Quantity
    unit: str = Field(min_length=1, max_length=FieldLength.UNIT)
    expiry_date: date
    opened_at: date | None = None
    note: str | None = Field(None, max_length=FieldLength.NOTE)


class CabinetItemUpdate(UpdateModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"profile_id", "location_id", "opened_at", "note"})

    profile_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    quantity: Quantity | None = None
    unit: str | None = Field(None, min_length=1, max_length=FieldLength.UNIT)
    expiry_date: date | None = None
    opened_at: date | None = None
    note: str | None = Field(None, max_length=FieldLength.NOTE)
    status: CabinetItemStatus | None = None


class CabinetItemRead(ORMModel):
    id: uuid.UUID
    drug: DrugSummary
    profile_id: uuid.UUID | None
    location: LocationRead | None
    quantity: Decimal
    unit: str
    expiry_date: date
    opened_at: date | None
    note: str | None
    status: CabinetItemStatus
    created_at: datetime


class ScheduleCreate(BaseModel):
    cabinet_item_id: uuid.UUID
    profile_id: uuid.UUID | None = None
    dose_amount: DoseAmount
    dose_unit: str = Field(min_length=1, max_length=FieldLength.UNIT)
    intake_times: IntakeTimes
    start_date: date
    end_date: date | None = None

    @model_validator(mode="after")
    def check_dates(self) -> "ScheduleCreate":
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date must not be earlier than start_date")
        self.intake_times = sorted(set(self.intake_times))
        return self


class ScheduleUpdate(UpdateModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"end_date"})

    dose_amount: DoseAmount | None = None
    dose_unit: str | None = Field(None, min_length=1, max_length=FieldLength.UNIT)
    intake_times: IntakeTimes | None = None
    end_date: date | None = None
    is_active: bool | None = None


class ScheduleRead(ORMModel):
    id: uuid.UUID
    cabinet_item_id: uuid.UUID
    profile_id: uuid.UUID | None
    dose_amount: Decimal
    dose_unit: str
    intake_times: list[time]
    start_date: date
    end_date: date | None
    is_active: bool
    created_at: datetime


class IntakeRead(ORMModel):
    id: uuid.UUID
    schedule_id: uuid.UUID
    planned_at: datetime
    status: IntakeStatus
    taken_at: datetime | None
    snooze_count: int
    snoozed_until: datetime | None


class AdherenceRead(BaseModel):
    date_from: datetime
    date_to: datetime
    planned: int
    taken: int
    missed: int
    adherence_percent: Decimal | None


class IntakeStatusUpdate(BaseModel):
    status: IntakeStatus


class RecognitionRead(ORMModel):
    id: uuid.UUID
    status: RecognitionStatus
    barcode: str | None
    ocr_text: str | None
    matched_drug: DrugSummary | None
    confidence: Decimal | None
    candidates: list[dict[str, object]]
    is_confirmed: bool
    created_at: datetime


class RecognitionConfirm(BaseModel):
    drug_id: uuid.UUID
