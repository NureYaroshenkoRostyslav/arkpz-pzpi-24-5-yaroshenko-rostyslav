import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import Defaults, FieldLength
from app.core.enums import Locale, Sex, SubscriptionPlan, UnitSystem, UserRole
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.db.types import EncryptedText


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(FieldLength.EMAIL), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(FieldLength.PASSWORD_HASH))
    full_name: Mapped[str] = mapped_column(String(FieldLength.PERSON_NAME))
    role: Mapped[UserRole] = mapped_column(str_enum(UserRole), default=UserRole.USER)
    locale: Mapped[Locale] = mapped_column(str_enum(Locale, FieldLength.LOCALE), default=Defaults.LOCALE)
    timezone: Mapped[str] = mapped_column(String(FieldLength.TIMEZONE), default=Defaults.TIMEZONE)
    unit_system: Mapped[UnitSystem] = mapped_column(str_enum(UnitSystem), default=UnitSystem.METRIC)
    plan: Mapped[SubscriptionPlan] = mapped_column(str_enum(SubscriptionPlan), default=SubscriptionPlan.FREE)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profiles: Mapped[list["HealthProfile"]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
        foreign_keys="HealthProfile.owner_id",
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class RefreshToken(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(FieldLength.TOKEN_HASH), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="refresh_tokens")


class HealthProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "health_profiles"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    display_name: Mapped[str] = mapped_column(String(FieldLength.SHORT_NAME))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    birth_date: Mapped[date | None] = mapped_column(Date)
    sex: Mapped[Sex | None] = mapped_column(str_enum(Sex))
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    is_pregnant: Mapped[bool] = mapped_column(Boolean, default=False)
    allergies: Mapped[str | None] = mapped_column(EncryptedText)
    chronic_conditions: Mapped[str | None] = mapped_column(EncryptedText)
    notes: Mapped[str | None] = mapped_column(Text)

    caregiver_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    owner: Mapped[User] = relationship(back_populates="profiles", foreign_keys=[owner_id])
    caregiver: Mapped[User | None] = relationship(foreign_keys=[caregiver_id])
