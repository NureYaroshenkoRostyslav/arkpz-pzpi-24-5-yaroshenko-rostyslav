import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import FieldLength, Validation
from app.core.enums import AlertParameter, AlertSeverity, AlertStatus, DeviceStatus
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.models.cabinet import StorageLocation
from app.models.user import User


class Device(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint(
            f"measure_interval_s BETWEEN {Validation.MEASURE_INTERVAL_MIN_S} "
            f"AND {Validation.MEASURE_INTERVAL_MAX_S}",
            name="interval_range",
        ),
        CheckConstraint(
            f"battery_level IS NULL OR battery_level BETWEEN {Validation.PERCENT_MIN} "
            f"AND {Validation.PERCENT_MAX}",
            name="battery_range",
        ),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("storage_locations.id", ondelete="SET NULL"), index=True
    )
    serial_number: Mapped[str] = mapped_column(String(FieldLength.SERIAL_NUMBER), unique=True)
    name: Mapped[str] = mapped_column(String(FieldLength.SHORT_NAME))
    token_hash: Mapped[str] = mapped_column(String(FieldLength.TOKEN_HASH), unique=True)
    firmware_version: Mapped[str | None] = mapped_column(String(FieldLength.FIRMWARE_VERSION))
    status: Mapped[DeviceStatus] = mapped_column(str_enum(DeviceStatus), default=DeviceStatus.ACTIVE)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    location_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    battery_level: Mapped[int | None] = mapped_column(SmallInteger)
    measure_interval_s: Mapped[int] = mapped_column(Integer, default=Validation.DEFAULT_MEASURE_INTERVAL_S)

    location: Mapped[StorageLocation | None] = relationship(lazy="joined")
    owner: Mapped[User] = relationship()


class Telemetry(Base):
    __tablename__ = "telemetry"
    __table_args__ = (
        UniqueConstraint("device_id", "measured_at"),
        Index("ix_telemetry_device_time", "device_id", "measured_at"),
        Index("ix_telemetry_location_time", "location_id", "measured_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("storage_locations.id", ondelete="SET NULL")
    )
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    temperature_c: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    humidity: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    light_lux: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Alert(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index(
            "uq_alerts_active_parameter",
            "location_id",
            "parameter",
            unique=True,
            postgresql_where=text(f"status = '{AlertStatus.ACTIVE.value}'"),
        ),
    )

    location_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("storage_locations.id", ondelete="CASCADE"), index=True
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    parameter: Mapped[AlertParameter] = mapped_column(str_enum(AlertParameter))
    severity: Mapped[AlertSeverity] = mapped_column(str_enum(AlertSeverity))
    status: Mapped[AlertStatus] = mapped_column(str_enum(AlertStatus), default=AlertStatus.ACTIVE)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    max_deviation: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    message: Mapped[str | None] = mapped_column(String(FieldLength.ALERT_MESSAGE))

    location: Mapped[StorageLocation] = relationship(lazy="joined")
