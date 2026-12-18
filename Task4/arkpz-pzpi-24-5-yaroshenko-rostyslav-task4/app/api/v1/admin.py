import uuid
from typing import Annotated

from fastapi import APIRouter, File, Query, Response, UploadFile, status

from app.api.deps import (
    AdminUser,
    AuditServiceDep,
    BackupServiceDep,
    CatalogTransferServiceDep,
    CertificateServiceDep,
    ClientIP,
    JobRunnerDep,
    PageDep,
    SettingsDep,
    StatisticsServiceDep,
    SystemSettingServiceDep,
)
from app.api.pagination import to_page
from app.core.constants import AuditAction, Uploads
from app.core.enums import CertificateKind, JobName, TransferFormat
from app.core.exceptions import PayloadTooLargeError
from app.schemas.admin import (
    BackupRead,
    CatalogImportResult,
    CertificateIssue,
    CertificateRead,
    IssuedCertificate,
    JobStateRead,
    SystemStatistics,
)
from app.schemas.common import Page
from app.schemas.settings import SystemConfig
from app.schemas.users import AuditLogRead

router = APIRouter(prefix="/admin", tags=["admin"])

_MEDIA_TYPES = {TransferFormat.JSON: "application/json", TransferFormat.CSV: "text/csv; charset=utf-8"}
_PEM_MEDIA_TYPE = "application/x-pem-file"


@router.get("/audit-logs", response_model=Page[AuditLogRead])
def list_audit_logs(
    _: AdminUser,
    service: AuditServiceDep,
    page: PageDep,
    user_id: uuid.UUID | None = None,
    action: str | None = None,
) -> object:
    return to_page(service.search(user_id, action, page.limit, page.offset), page, AuditLogRead)


@router.get("/statistics", response_model=SystemStatistics)
def get_statistics(_: AdminUser, service: StatisticsServiceDep) -> SystemStatistics:
    return service.collect()


@router.get("/settings", response_model=SystemConfig)
def get_settings(_: AdminUser, service: SystemSettingServiceDep) -> SystemConfig:
    return service.get()


@router.put("/settings", response_model=SystemConfig)
def update_settings(
    config: SystemConfig, admin: AdminUser, service: SystemSettingServiceDep, ip: ClientIP
) -> SystemConfig:
    return service.update(admin, config, ip)


@router.get("/catalog/export", response_class=Response)
def export_catalog(
    admin: AdminUser,
    service: CatalogTransferServiceDep,
    ip: ClientIP,
    file_format: Annotated[TransferFormat, Query(alias="format")] = TransferFormat.JSON,
) -> Response:
    return Response(
        content=service.export(admin, file_format, ip),
        media_type=_MEDIA_TYPES[file_format],
        headers={"Content-Disposition": f'attachment; filename="catalog.{file_format.value}"'},
    )


@router.post("/catalog/import", response_model=CatalogImportResult)
def import_catalog(
    admin: AdminUser,
    service: CatalogTransferServiceDep,
    settings: SettingsDep,
    ip: ClientIP,
    file: Annotated[UploadFile, File()],
    file_format: Annotated[TransferFormat, Query(alias="format")] = TransferFormat.JSON,
    dry_run: bool = False,
) -> CatalogImportResult:
    max_bytes = settings.max_upload_mb * Uploads.BYTES_IN_MB
    content = file.file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise PayloadTooLargeError("file_too_large", limit=settings.max_upload_mb)
    return service.import_catalog(admin, content, file_format, dry_run, ip)


@router.get("/backups", response_model=list[BackupRead])
def list_backups(_: AdminUser, service: BackupServiceDep) -> list[BackupRead]:
    return service.list_backups()


@router.post("/backups", response_model=BackupRead, status_code=status.HTTP_201_CREATED)
def create_backup(admin: AdminUser, service: BackupServiceDep, ip: ClientIP) -> BackupRead:
    return service.create(admin, ip)


@router.post("/backups/{name}/restore", response_model=BackupRead)
def restore_backup(name: str, admin: AdminUser, service: BackupServiceDep, ip: ClientIP) -> BackupRead:
    return service.restore(admin, name, ip)


@router.delete("/backups/{name}", status_code=status.HTTP_204_NO_CONTENT)
def delete_backup(name: str, admin: AdminUser, service: BackupServiceDep, ip: ClientIP) -> None:
    service.delete(admin, name, ip)


@router.get("/certificates", response_model=Page[CertificateRead])
def list_certificates(
    _: AdminUser,
    service: CertificateServiceDep,
    page: PageDep,
    kind: CertificateKind | None = None,
    active_only: bool = False,
) -> object:
    return to_page(service.search(kind, active_only, page.limit, page.offset), page, CertificateRead)


@router.post("/certificates", response_model=IssuedCertificate, status_code=status.HTTP_201_CREATED)
def issue_certificate(
    data: CertificateIssue, admin: AdminUser, service: CertificateServiceDep, ip: ClientIP
) -> IssuedCertificate:
    return service.issue(admin, data, ip)


@router.get("/certificates/revocation-list", response_class=Response)
def get_revocation_list(_: AdminUser, service: CertificateServiceDep) -> Response:
    return Response(content=service.revocation_list(), media_type=_PEM_MEDIA_TYPE)


@router.post("/certificates/{certificate_id}/revoke", response_model=CertificateRead)
def revoke_certificate(
    certificate_id: uuid.UUID, admin: AdminUser, service: CertificateServiceDep, ip: ClientIP
) -> object:
    return service.revoke(admin, certificate_id, ip)


@router.get("/jobs", response_model=list[JobStateRead])
def list_jobs(_: AdminUser, runner: JobRunnerDep) -> object:
    return runner.list_states()


@router.post("/jobs/{name}/run", response_model=JobStateRead)
def run_job(
    name: JobName, admin: AdminUser, runner: JobRunnerDep, audit: AuditServiceDep, ip: ClientIP
) -> object:
    audit.record_now(AuditAction.JOB_RUN, "job", name.value, admin.id, ip)
    return runner.run_now(name)
