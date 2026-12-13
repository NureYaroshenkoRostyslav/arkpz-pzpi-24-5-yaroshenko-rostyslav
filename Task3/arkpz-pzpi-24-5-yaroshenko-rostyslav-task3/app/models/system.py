import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Identity,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import FieldLength
from app.core.enums import CertificateKind, JobStatus
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum
from app.db.types import EncryptedText


class Notification(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(FieldLength.NOTIFICATION_KIND))
    title: Mapped[str] = mapped_column(String(FieldLength.TITLE))
    body: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(FieldLength.DEDUPE_KEY))


class AuditLog(CreatedAtMixin, Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(FieldLength.AUDIT_ACTION))
    entity: Mapped[str] = mapped_column(String(FieldLength.AUDIT_ENTITY))
    entity_id: Mapped[str | None] = mapped_column(String(FieldLength.ENTITY_ID))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(FieldLength.IP_ADDRESS))


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(FieldLength.SETTING_KEY), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class JobState(Base):
    __tablename__ = "job_states"

    name: Mapped[str] = mapped_column(String(FieldLength.JOB_NAME), primary_key=True)
    status: Mapped[JobStatus] = mapped_column(str_enum(JobStatus))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processed: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text)


class Certificate(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "certificates"

    kind: Mapped[CertificateKind] = mapped_column(str_enum(CertificateKind))
    common_name: Mapped[str] = mapped_column(String(FieldLength.TITLE))
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), index=True
    )
    serial_number: Mapped[str] = mapped_column(String(FieldLength.CERTIFICATE_SERIAL), unique=True)
    fingerprint: Mapped[str] = mapped_column(String(FieldLength.FINGERPRINT), unique=True)
    certificate_pem: Mapped[str] = mapped_column(Text)
    private_key_pem: Mapped[str | None] = mapped_column(EncryptedText)
    not_before: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    not_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
