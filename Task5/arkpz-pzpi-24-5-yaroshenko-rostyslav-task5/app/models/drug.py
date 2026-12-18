import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import FieldLength, Validation
from app.core.enums import InstructionLevel, Locale
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, str_enum

drug_substances = Table(
    "drug_substances",
    Base.metadata,
    Column("drug_id", ForeignKey("drugs.id", ondelete="CASCADE"), primary_key=True),
    Column("substance_id", ForeignKey("active_substances.id", ondelete="RESTRICT"), primary_key=True),
)


class Manufacturer(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "manufacturers"

    name: Mapped[str] = mapped_column(String(FieldLength.TITLE), unique=True)
    country: Mapped[str | None] = mapped_column(String(FieldLength.COUNTRY))


class ActiveSubstance(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "active_substances"

    inn_name: Mapped[str] = mapped_column(String(FieldLength.TITLE), unique=True)
    name_uk: Mapped[str] = mapped_column(String(FieldLength.TITLE))


class Drug(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "drugs"
    __table_args__ = (
        CheckConstraint(
            "storage_temp_min IS NULL OR storage_temp_max IS NULL OR storage_temp_min <= storage_temp_max",
            name="storage_temp_range",
        ),
        CheckConstraint(
            f"storage_humidity_max IS NULL OR storage_humidity_max BETWEEN {Validation.PERCENT_MIN} "
            f"AND {Validation.PERCENT_MAX}",
            name="storage_humidity_range",
        ),
        Index(
            "ix_drugs_trade_name_trgm",
            "trade_name",
            postgresql_using="gin",
            postgresql_ops={"trade_name": "gin_trgm_ops"},
        ),
    )

    trade_name: Mapped[str] = mapped_column(String(FieldLength.TITLE))
    manufacturer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("manufacturers.id", ondelete="SET NULL"), index=True
    )
    dosage_form: Mapped[str] = mapped_column(String(FieldLength.DOSAGE_FORM))
    strength: Mapped[str | None] = mapped_column(String(FieldLength.STRENGTH))
    barcode: Mapped[str | None] = mapped_column(String(FieldLength.BARCODE), unique=True)
    registration_number: Mapped[str | None] = mapped_column(String(FieldLength.REGISTRATION_NUMBER))
    is_prescription: Mapped[bool] = mapped_column(Boolean, default=False)
    storage_temp_min: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    storage_temp_max: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    storage_humidity_max: Mapped[int | None] = mapped_column(SmallInteger)
    protect_from_light: Mapped[bool] = mapped_column(Boolean, default=False)
    room_temp_hours_max: Mapped[int | None] = mapped_column(Integer)

    manufacturer: Mapped[Manufacturer | None] = relationship(lazy="joined")
    substances: Mapped[list[ActiveSubstance]] = relationship(
        secondary=drug_substances, lazy="selectin", order_by=ActiveSubstance.inn_name
    )
    instructions: Mapped[list["Instruction"]] = relationship(
        back_populates="drug", cascade="all, delete-orphan"
    )


class Instruction(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "instructions"
    __table_args__ = (UniqueConstraint("drug_id", "language", "version"),)

    drug_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drugs.id", ondelete="CASCADE"), index=True)
    language: Mapped[Locale] = mapped_column(str_enum(Locale, FieldLength.LOCALE))
    version: Mapped[int] = mapped_column(Integer, default=1)
    source_url: Mapped[str | None] = mapped_column(String(FieldLength.URL))
    indications: Mapped[str] = mapped_column(Text)
    dosage: Mapped[str] = mapped_column(Text)
    contraindications: Mapped[str] = mapped_column(Text)
    side_effects: Mapped[str] = mapped_column(Text)
    interactions: Mapped[str | None] = mapped_column(Text)
    storage: Mapped[str | None] = mapped_column(Text)
    contraindication_tags: Mapped[list[str]] = mapped_column(ARRAY(String(FieldLength.TAG)), default=list)
    dosage_rules: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )

    drug: Mapped[Drug] = relationship(back_populates="instructions")
    adapted_versions: Mapped[list["AdaptedInstruction"]] = relationship(
        back_populates="instruction", cascade="all, delete-orphan"
    )


class AdaptedInstruction(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "adapted_instructions"
    __table_args__ = (UniqueConstraint("instruction_id", "level", "language"),)

    instruction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("instructions.id", ondelete="CASCADE"), index=True
    )
    level: Mapped[InstructionLevel] = mapped_column(str_enum(InstructionLevel))
    language: Mapped[Locale] = mapped_column(str_enum(Locale, FieldLength.LOCALE))
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    is_validated: Mapped[bool] = mapped_column(Boolean, default=False)

    instruction: Mapped[Instruction] = relationship(back_populates="adapted_versions")
