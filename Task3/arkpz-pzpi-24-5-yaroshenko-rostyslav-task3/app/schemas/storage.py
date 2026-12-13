import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from app.core.enums import ConnectionStatus, StorageRisk
from app.schemas.cabinet import LocationRead
from app.schemas.drugs import DrugSummary


class StorageConditionsRead(BaseModel):
    temperature_min_c: Decimal | None
    temperature_max_c: Decimal | None
    humidity_max: int | None
    protect_from_light: bool


class StorageConflictRead(BaseModel):
    warmer_drug: str
    colder_drug: str
    required_min_c: Decimal
    allowed_max_c: Decimal
    recommendation: str


class LocationStateRead(BaseModel):
    location: LocationRead
    connection: ConnectionStatus
    conditions: StorageConditionsRead
    conflicts: list[StorageConflictRead]
    temperature_c: Decimal | None
    humidity: Decimal | None
    measured_at: datetime | None


class ItemRiskRead(BaseModel):
    cabinet_item_id: uuid.UUID
    drug: DrugSummary
    temperature_max_c: Decimal | None
    mkt_24h_c: Decimal | None
    mkt_30d_c: Decimal | None
    hours_above_limit: Decimal | None
    hours_above_limit_allowed: int | None
    risk: StorageRisk
    recommendation: str


class LocationRiskRead(BaseModel):
    location: LocationRead
    assessed_at: datetime
    items: list[ItemRiskRead]
