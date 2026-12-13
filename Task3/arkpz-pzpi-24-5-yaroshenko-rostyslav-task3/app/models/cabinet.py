import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import Amount, FieldLength
from app.core.enums import CabinetItemStatus, IntakeStatus, LocationKind, RecognitionStatus
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.models.drug import Drug
from app.models.user import HealthProfile, User


class Recognition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recognitions"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    image_path: Mapped[str | None] = mapped_column(String(FieldLength.URL))
    status: Mapped[RecognitionStatus] = mapped_column(
        str_enum(RecognitionStatus), default=RecognitionStatus.PENDING
    )
    barcode: Mapped[str | None] = mapped_column(String(FieldLength.BARCODE))
    ocr_text: Mapped[str | None] = mapped_column(Text)
    matched_drug_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("drugs.id", ondelete="SET NULL"))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)

    matched_drug: Mapped[Drug | None] = relationship(lazy="joined")


class StorageLocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "storage_locations"
    __table_args__ = (UniqueConstraint("owner_id", "name"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(FieldLength.SHORT_NAME))
    kind: Mapped[LocationKind] = mapped_column(str_enum(LocationKind), default=LocationKind.CABINET)


class CabinetItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cabinet_items"
    __table_args__ = (CheckConstraint("quantity >= 0", name="quantity_non_negative"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("health_profiles.id", ondelete="SET NULL")
    )
    drug_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drugs.id", ondelete="RESTRICT"), index=True)
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("storage_locations.id", ondelete="SET NULL"), index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(Amount.QUANTITY_DIGITS, Amount.DECIMAL_PLACES))
    unit: Mapped[str] = mapped_column(String(FieldLength.UNIT))
    expiry_date: Mapped[date] = mapped_column(Date, index=True)
    opened_at: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(FieldLength.NOTE))
    status: Mapped[CabinetItemStatus] = mapped_column(
        str_enum(CabinetItemStatus), default=CabinetItemStatus.ACTIVE
    )

    owner: Mapped[User] = relationship()
    profile: Mapped[HealthProfile | None] = relationship()
    drug: Mapped[Drug] = relationship(lazy="joined")
    location: Mapped[StorageLocation | None] = relationship(lazy="joined")
    schedules: Mapped[list["Schedule"]] = relationship(
        back_populates="cabinet_item", cascade="all, delete-orphan"
    )
    placements: Mapped[list["ItemPlacement"]] = relationship(cascade="all, delete-orphan")


class ItemPlacement(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "item_placements"

    cabinet_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cabinet_items.id", ondelete="CASCADE"), index=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("storage_locations.id", ondelete="SET NULL"), index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Schedule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "schedules"
    __table_args__ = (
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="date_range"),
        CheckConstraint("dose_amount > 0", name="dose_positive"),
    )

    cabinet_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cabinet_items.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("health_profiles.id", ondelete="SET NULL")
    )
    dose_amount: Mapped[Decimal] = mapped_column(Numeric(Amount.DOSE_DIGITS, Amount.DECIMAL_PLACES))
    dose_unit: Mapped[str] = mapped_column(String(FieldLength.UNIT))
    intake_times: Mapped[list[time]] = mapped_column(ARRAY(Time))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    profile: Mapped[HealthProfile | None] = relationship()
    cabinet_item: Mapped[CabinetItem] = relationship(back_populates="schedules", lazy="joined")
    intakes: Mapped[list["Intake"]] = relationship(
        back_populates="schedule", cascade="all, delete-orphan", order_by="Intake.planned_at"
    )


class Intake(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "intakes"
    __table_args__ = (UniqueConstraint("schedule_id", "planned_at"),)

    schedule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schedules.id", ondelete="CASCADE"), index=True)
    planned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[IntakeStatus] = mapped_column(str_enum(IntakeStatus), default=IntakeStatus.PLANNED)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    snooze_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    schedule: Mapped[Schedule] = relationship(back_populates="intakes")
