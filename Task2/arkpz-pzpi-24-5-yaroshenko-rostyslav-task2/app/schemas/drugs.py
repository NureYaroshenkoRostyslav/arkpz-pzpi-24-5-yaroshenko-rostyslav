import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, ClassVar

from pydantic import BaseModel, Field, model_validator

from app.core.constants import FieldLength, Validation
from app.core.enums import Locale
from app.schemas.common import ORMModel, UpdateModel

Barcode = Field(None, pattern=Validation.BARCODE_PATTERN)
Temperature = Field(None, ge=Validation.TEMPERATURE_MIN_C, le=Validation.TEMPERATURE_MAX_C)
Percent = Field(None, ge=Validation.PERCENT_MIN, le=Validation.PERCENT_MAX)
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
    manufacturer: ManufacturerRead | None
    substances: list[SubstanceRead]
    created_at: datetime
    updated_at: datetime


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


class InstructionRead(InstructionCreate, ORMModel):
    id: uuid.UUID
    drug_id: uuid.UUID
    version: int
    created_at: datetime
