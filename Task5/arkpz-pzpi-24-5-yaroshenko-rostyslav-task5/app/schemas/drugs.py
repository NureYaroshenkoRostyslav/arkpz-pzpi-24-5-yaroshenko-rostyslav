import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, ClassVar

from pydantic import BaseModel, Field, model_validator

from app.core.constants import FieldLength, Validation
from app.core.enums import InstructionLevel, InstructionSection, Locale
from app.schemas.common import ORMModel, UpdateModel

Barcode = Field(None, pattern=Validation.BARCODE_PATTERN)
Temperature = Field(None, ge=Validation.TEMPERATURE_MIN_C, le=Validation.TEMPERATURE_MAX_C)
Percent = Field(None, ge=Validation.PERCENT_MIN, le=Validation.PERCENT_MAX)
RoomTemperatureHours = Field(None, ge=0, le=Validation.ROOM_TEMPERATURE_HOURS_MAX)
ContraindicationTag = Annotated[str, Field(min_length=1, max_length=FieldLength.TAG)]


class ManufacturerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=FieldLength.TITLE)
    country: str | None = Field(None, max_length=FieldLength.COUNTRY)


class ManufacturerRead(ManufacturerCreate, ORMModel):
    id: uuid.UUID


class SubstanceCreate(BaseModel):
    inn_name: str = Field(min_length=1, max_length=FieldLength.TITLE)
    name_uk: str = Field(min_length=1, max_length=FieldLength.TITLE)


class SubstanceRead(SubstanceCreate, ORMModel):
    id: uuid.UUID


class StorageRequirements(BaseModel):
    storage_temp_min: Decimal | None = Temperature
    storage_temp_max: Decimal | None = Temperature
    storage_humidity_max: int | None = Percent
    protect_from_light: bool = False
    room_temp_hours_max: int | None = RoomTemperatureHours

    @model_validator(mode="after")
    def check_temperature_range(self) -> "StorageRequirements":
        low, high = self.storage_temp_min, self.storage_temp_max
        if low is not None and high is not None and low > high:
            raise ValueError("storage_temp_min must not exceed storage_temp_max")
        return self


class DrugCreate(StorageRequirements):
    trade_name: str = Field(min_length=1, max_length=FieldLength.TITLE)
    manufacturer_id: uuid.UUID | None = None
    dosage_form: str = Field(min_length=1, max_length=FieldLength.DOSAGE_FORM)
    strength: str | None = Field(None, max_length=FieldLength.STRENGTH)
    barcode: str | None = Barcode
    registration_number: str | None = Field(None, max_length=FieldLength.REGISTRATION_NUMBER)
    is_prescription: bool = False
    substance_ids: list[uuid.UUID] = Field(default_factory=list)


class DrugUpdate(UpdateModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset(
        {
            "manufacturer_id",
            "strength",
            "barcode",
            "registration_number",
            "storage_temp_min",
            "storage_temp_max",
            "storage_humidity_max",
            "room_temp_hours_max",
        }
    )

    trade_name: str | None = Field(None, min_length=1, max_length=FieldLength.TITLE)
    manufacturer_id: uuid.UUID | None = None
    dosage_form: str | None = Field(None, min_length=1, max_length=FieldLength.DOSAGE_FORM)
    strength: str | None = Field(None, max_length=FieldLength.STRENGTH)
    barcode: str | None = Barcode
    registration_number: str | None = Field(None, max_length=FieldLength.REGISTRATION_NUMBER)
    is_prescription: bool | None = None
    storage_temp_min: Decimal | None = Temperature
    storage_temp_max: Decimal | None = Temperature
    storage_humidity_max: int | None = Percent
    protect_from_light: bool | None = None
    room_temp_hours_max: int | None = RoomTemperatureHours
    substance_ids: list[uuid.UUID] | None = None


class DrugSummary(ORMModel):
    id: uuid.UUID
    trade_name: str
    dosage_form: str
    strength: str | None


class DrugRead(DrugSummary):
    barcode: str | None
    registration_number: str | None
    is_prescription: bool
    storage_temp_min: Decimal | None
    storage_temp_max: Decimal | None
    storage_humidity_max: int | None
    protect_from_light: bool
    room_temp_hours_max: int | None
    manufacturer: ManufacturerRead | None
    substances: list[SubstanceRead]
    created_at: datetime
    updated_at: datetime


class DosageRule(BaseModel):
    text: str = Field(min_length=1)
    min_age_years: int | None = Field(None, ge=0, le=Validation.AGE_MAX_YEARS)
    max_age_years: int | None = Field(None, ge=0, le=Validation.AGE_MAX_YEARS)
    min_weight_kg: Decimal | None = Field(None, ge=0, le=Validation.WEIGHT_MAX_KG)
    max_weight_kg: Decimal | None = Field(None, ge=0, le=Validation.WEIGHT_MAX_KG)


class InstructionCreate(BaseModel):
    language: Locale
    source_url: str | None = Field(None, max_length=FieldLength.URL)
    indications: str = Field(min_length=1)
    dosage: str = Field(min_length=1)
    contraindications: str = Field(min_length=1)
    side_effects: str = Field(min_length=1)
    interactions: str | None = None
    storage: str | None = None
    contraindication_tags: list[ContraindicationTag] = Field(default_factory=list)
    dosage_rules: list[DosageRule] = Field(default_factory=list)


class InstructionRead(InstructionCreate, ORMModel):
    id: uuid.UUID
    drug_id: uuid.UUID
    version: int
    created_at: datetime


class AdaptedSection(BaseModel):
    section: InstructionSection
    title: str
    items: list[str]
    is_official_text: bool


class HealthWarning(BaseModel):
    tag: str
    message: str


class PersonalizationRead(BaseModel):
    profile_id: uuid.UUID
    warnings: list[HealthWarning]
    unverified_tags: list[str]
    dosage: list[str]


class AdaptedInstructionRead(BaseModel):
    drug_id: uuid.UUID
    instruction_id: uuid.UUID
    version: int
    language: Locale
    level: InstructionLevel
    is_validated: bool
    personalization: PersonalizationRead | None
    sections: list[AdaptedSection]
