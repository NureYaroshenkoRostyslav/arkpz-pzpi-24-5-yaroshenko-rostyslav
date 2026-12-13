import uuid

from fastapi import APIRouter

from app.api.deps import AdminUser, AuditServiceDep, PageDep
from app.api.pagination import to_page
from app.schemas.common import Page
from app.schemas.users import AuditLogRead

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/audit-logs", response_model=Page[AuditLogRead])
def list_audit_logs(
    _: AdminUser,
    service: AuditServiceDep,
    page: PageDep,
    user_id: uuid.UUID | None = None,
    action: str | None = None,
) -> object:
    return to_page(service.search(user_id, action, page.limit, page.offset), page, AuditLogRead)
