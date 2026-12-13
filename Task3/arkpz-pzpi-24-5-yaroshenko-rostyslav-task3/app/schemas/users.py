import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import ClassVar

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.constants import Defaults, FieldLength, Validation
from app.core.enums import Locale, Sex, SubscriptionPlan, UnitSystem, UserRole
from app.schemas.common import ORMModel, TimeZoneName, UpdateModel

Password = Field(min_length=Validation.PASSWORD_MIN_LENGTH, max_length=Validation.PASSWORD_MAX_LENGTH)


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Password
    full_name: str = Field(min_length=1, max_length=FieldLength.PERSON_NAME)
    locale: Locale = Defaults.LOCALE
    timezone: TimeZoneName = Defaults.TIMEZONE
    unit_system: UnitSystem = UnitSystem.METRIC

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=Validation.PASSWORD_MAX_LENGTH)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int


class UserRead(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    locale: Locale
    timezone: str
    unit_system: UnitSystem
    plan: SubscriptionPlan
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class UserUpdate(UpdateModel):
    full_name: str | None = Field(None, min_length=1, max_length=FieldLength.PERSON_NAME)
    locale: Locale | None = None
    timezone: TimeZoneName | None = None
    unit_system: UnitSystem | None = None


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=Validation.PASSWORD_MAX_LENGTH)
    new_password: str = Password


class AdminUserUpdate(UpdateModel):
    role: UserRole | None = None
    is_active: bool | None = None
    plan: SubscriptionPlan | None = None


class HealthProfileBase(BaseModel):
    display_name: str = Field(min_length=1, max_length=FieldLength.SHORT_NAME)
    is_primary: bool = False
    birth_date: date | None = None
    sex: Sex | None = None
    weight_kg: Decimal | None = Field(None, gt=0, le=Validation.WEIGHT_MAX_KG)
    is_pregnant: bool = False
    allergies: str | None = None
    chronic_conditions: str | None = None
    notes: str | None = None


class HealthProfileCreate(HealthProfileBase):
    pass


class HealthProfileUpdate(UpdateModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset(
        {"birth_date", "sex", "weight_kg", "allergies", "chronic_conditions", "notes"}
    )

    display_name: str | None = Field(None, min_length=1, max_length=FieldLength.SHORT_NAME)
    is_primary: bool | None = None
    birth_date: date | None = None
    sex: Sex | None = None
    weight_kg: Decimal | None = Field(None, gt=0, le=Validation.WEIGHT_MAX_KG)
    is_pregnant: bool | None = None
    allergies: str | None = None
    chronic_conditions: str | None = None
    notes: str | None = None


class HealthProfileRead(HealthProfileBase, ORMModel):
    id: uuid.UUID
    caregiver_id: uuid.UUID | None
    created_at: datetime


class NotificationRead(ORMModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    is_read: bool
    created_at: datetime


class AuditLogRead(ORMModel):
    id: int
    user_id: uuid.UUID | None
    action: str
    entity: str
    entity_id: str | None
    details: dict[str, object]
    ip_address: str | None
    created_at: datetime


class CaregiverAssign(BaseModel):
    email: EmailStr


class AccountDelete(BaseModel):
    password: str = Field(min_length=1, max_length=Validation.PASSWORD_MAX_LENGTH)


class UsageCounter(BaseModel):
    used: int
    limit: int | None


class PlanUsage(BaseModel):
    plan: SubscriptionPlan
    recognitions_per_month: UsageCounter
    scheduled_drugs: UsageCounter
    devices: UsageCounter
