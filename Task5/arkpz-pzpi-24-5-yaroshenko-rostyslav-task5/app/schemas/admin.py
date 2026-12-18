import uuid
from datetime import datetime
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.constants import CertificateRules, FieldLength, TransferRules, Validation
from app.core.enums import CertificateKind, JobName, JobStatus
from app.schemas.common import ORMModel
from app.schemas.drugs import Barcode, InstructionCreate, StorageRequirements


class BackupRead(BaseModel):
    name: str
    size_bytes: int
    created_at: datetime


class CertificateIssue(BaseModel):
    device_id: uuid.UUID | None = None
    host_name: str | None = Field(
        None, max_length=FieldLength.HOST_NAME, pattern=Validation.HOST_NAME_PATTERN
    )
    valid_days: int = Field(CertificateRules.LEAF_DAYS, ge=1, le=CertificateRules.MAX_LEAF_DAYS)

    @model_validator(mode="after")
    def check_subject(self) -> Self:
        if (self.device_id is None) == (self.host_name is None):
            raise ValueError("Specify either device_id or host_name")
        return self


class CertificateRead(ORMModel):
    id: uuid.UUID
    kind: CertificateKind
    common_name: str
    device_id: uuid.UUID | None
    serial_number: str
    fingerprint: str
    not_before: datetime
    not_after: datetime
    revoked_at: datetime | None


class IssuedCertificate(BaseModel):
    certificate: CertificateRead
    certificate_pem: str
    private_key_pem: str
    authority_pem: str


class JobStateRead(ORMModel):
    name: JobName
    status: JobStatus
    started_at: datetime
    finished_at: datetime | None
    processed: int
    error: str | None


class SystemStatistics(BaseModel):
    version: str
    database_size_bytes: int
    users_by_role: dict[str, int]
    blocked_users: int
    totals: dict[str, int]
    recognitions_by_status: dict[str, int]
    active_alerts: int
    offline_devices: int
    jobs: list[JobStateRead]


class CatalogSubstance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inn_name: str = Field(min_length=1, max_length=FieldLength.TITLE)
    name_uk: str | None = Field(None, min_length=1, max_length=FieldLength.TITLE)

    @model_validator(mode="before")
    @classmethod
    def parse_text(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        inn_name, _, name_uk = value.partition(TransferRules.PAIR_SEPARATOR)
        return {"inn_name": inn_name.strip(), "name_uk": name_uk.strip() or None}


class CatalogRow(StorageRequirements):
    model_config = ConfigDict(extra="forbid")

    trade_name: str = Field(min_length=1, max_length=FieldLength.TITLE)
    manufacturer: str | None = Field(None, min_length=1, max_length=FieldLength.TITLE)
    manufacturer_country: str | None = Field(None, max_length=FieldLength.COUNTRY)
    dosage_form: str = Field(min_length=1, max_length=FieldLength.DOSAGE_FORM)
    strength: str | None = Field(None, max_length=FieldLength.STRENGTH)
    barcode: str | None = Barcode
    registration_number: str | None = Field(None, max_length=FieldLength.REGISTRATION_NUMBER)
    is_prescription: bool = False
    substances: list[CatalogSubstance] = Field(default_factory=list)
    instructions: list[InstructionCreate] = Field(default_factory=list)


class CatalogRowError(BaseModel):
    row: int
    field: str
    message: str


class CatalogImportResult(BaseModel):
    applied: bool
    created: int
    updated: int
    errors: list[CatalogRowError]
