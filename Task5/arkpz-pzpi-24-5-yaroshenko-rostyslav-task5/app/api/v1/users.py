import uuid

from fastapi import APIRouter, BackgroundTasks, status

from app.api.deps import (
    AccountServiceDep,
    AdminUser,
    ClientIP,
    ConfigDistributorDep,
    CurrentUser,
    NotificationServiceDep,
    PageDep,
    ProfileServiceDep,
    QuotaServiceDep,
    UserServiceDep,
)
from app.api.pagination import to_page
from app.core.enums import UserRole
from app.schemas.accounts import AccountExport
from app.schemas.common import Page
from app.schemas.users import (
    AccountDelete,
    AdminUserUpdate,
    CaregiverAssign,
    HealthProfileCreate,
    HealthProfileRead,
    HealthProfileUpdate,
    NotificationRead,
    PasswordChange,
    PlanUsage,
    UserRead,
    UserUpdate,
)

me_router = APIRouter(prefix="/users/me", tags=["profile"])
admin_router = APIRouter(prefix="/admin/users", tags=["admin"])


@me_router.get("", response_model=UserRead)
def get_me(user: CurrentUser) -> object:
    return user


@me_router.patch("", response_model=UserRead)
def update_me(data: UserUpdate, user: CurrentUser, service: UserServiceDep) -> object:
    return service.update_me(user, data)


@me_router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(data: PasswordChange, user: CurrentUser, service: UserServiceDep) -> None:
    service.change_password(user, data)


@me_router.get("/usage", response_model=PlanUsage)
def get_plan_usage(user: CurrentUser, service: QuotaServiceDep) -> PlanUsage:
    return service.usage(user)


@me_router.get("/export", response_model=AccountExport)
def export_account(user: CurrentUser, service: AccountServiceDep, ip: ClientIP) -> AccountExport:
    return service.export(user, ip)


@me_router.post("/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    data: AccountDelete,
    user: CurrentUser,
    service: AccountServiceDep,
    distributor: ConfigDistributorDep,
    background: BackgroundTasks,
    ip: ClientIP,
) -> None:
    background.add_task(distributor.retract, service.delete(user, data.password, ip))


@me_router.get("/profiles", response_model=Page[HealthProfileRead])
def list_profiles(user: CurrentUser, service: ProfileServiceDep, page: PageDep) -> object:
    return to_page(service.list(user, page.limit, page.offset), page, HealthProfileRead)


@me_router.post("/profiles", response_model=HealthProfileRead, status_code=status.HTTP_201_CREATED)
def create_profile(data: HealthProfileCreate, user: CurrentUser, service: ProfileServiceDep) -> object:
    return service.create(user, data)


@me_router.get("/profiles/{profile_id}", response_model=HealthProfileRead)
def get_profile(profile_id: uuid.UUID, user: CurrentUser, service: ProfileServiceDep) -> object:
    return service.get(user, profile_id)


@me_router.patch("/profiles/{profile_id}", response_model=HealthProfileRead)
def update_profile(
    profile_id: uuid.UUID, data: HealthProfileUpdate, user: CurrentUser, service: ProfileServiceDep
) -> object:
    return service.update(user, profile_id, data)


@me_router.delete("/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile_id: uuid.UUID, user: CurrentUser, service: ProfileServiceDep) -> None:
    service.delete(user, profile_id)


@me_router.put("/profiles/{profile_id}/caregiver", response_model=HealthProfileRead)
def assign_caregiver(
    profile_id: uuid.UUID,
    data: CaregiverAssign,
    user: CurrentUser,
    service: ProfileServiceDep,
    ip: ClientIP,
) -> object:
    return service.assign_caregiver(user, profile_id, data.email, ip)


@me_router.delete("/profiles/{profile_id}/caregiver", status_code=status.HTTP_204_NO_CONTENT)
def remove_caregiver(profile_id: uuid.UUID, user: CurrentUser, service: ProfileServiceDep) -> None:
    service.remove_caregiver(user, profile_id)


@me_router.get("/notifications", response_model=Page[NotificationRead])
def list_notifications(
    user: CurrentUser, service: NotificationServiceDep, page: PageDep, unread_only: bool = False
) -> object:
    result = service.list(user, unread_only, page.limit, page.offset)
    return to_page(result, page, NotificationRead)


@me_router.post("/notifications/{notification_id}/read", response_model=NotificationRead)
def mark_notification_read(
    notification_id: uuid.UUID, user: CurrentUser, service: NotificationServiceDep
) -> object:
    return service.mark_read(user, notification_id)


@me_router.post("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_notifications_read(user: CurrentUser, service: NotificationServiceDep) -> None:
    service.mark_all_read(user)


@admin_router.get("", response_model=Page[UserRead])
def admin_list_users(
    _: AdminUser,
    service: UserServiceDep,
    page: PageDep,
    query: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
) -> object:
    result = service.search(query, role, is_active, page.limit, page.offset)
    return to_page(result, page, UserRead)


@admin_router.get("/{user_id}", response_model=UserRead)
def admin_get_user(user_id: uuid.UUID, _: AdminUser, service: UserServiceDep) -> object:
    return service.get(user_id)


@admin_router.patch("/{user_id}", response_model=UserRead)
def admin_update_user(
    user_id: uuid.UUID, data: AdminUserUpdate, admin: AdminUser, service: UserServiceDep, ip: ClientIP
) -> object:
    return service.admin_update(admin, user_id, data, ip)


@admin_router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_user(
    user_id: uuid.UUID,
    admin: AdminUser,
    service: AccountServiceDep,
    distributor: ConfigDistributorDep,
    background: BackgroundTasks,
    ip: ClientIP,
) -> None:
    background.add_task(distributor.retract, service.delete_by_admin(admin, user_id, ip))
