from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Header, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.constants import Tokens
from app.core.enums import UserRole
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import PasswordHasher, TokenService
from app.db.session import get_session
from app.models import Device, User
from app.schemas.common import PageParams
from app.services.audit import AuditService
from app.services.auth import AuthService
from app.services.cabinet import CabinetService, StorageLocationService
from app.services.devices import DeviceService, TelemetryService
from app.services.drugs import DrugService
from app.services.recognitions import RecognitionService
from app.services.schedules import ScheduleService
from app.services.users import HealthProfileService, NotificationService, UserService

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
PageDep = Annotated[PageParams, Query()]

_bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache
def get_password_hasher() -> PasswordHasher:
    return PasswordHasher()


def get_token_service(settings: SettingsDep) -> TokenService:
    return TokenService(settings)


HasherDep = Annotated[PasswordHasher, Depends(get_password_hasher)]
TokenServiceDep = Annotated[TokenService, Depends(get_token_service)]


def get_client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


ClientIP = Annotated[str | None, Depends(get_client_ip)]


def get_audit_service(session: SessionDep) -> AuditService:
    return AuditService(session)


AuditServiceDep = Annotated[AuditService, Depends(get_audit_service)]


def get_auth_service(
    session: SessionDep, hasher: HasherDep, tokens: TokenServiceDep, audit: AuditServiceDep
) -> AuthService:
    return AuthService(session, hasher, tokens, audit)


def get_user_service(session: SessionDep, hasher: HasherDep, audit: AuditServiceDep) -> UserService:
    return UserService(session, hasher, audit)


def get_profile_service(session: SessionDep) -> HealthProfileService:
    return HealthProfileService(session)


def get_notification_service(session: SessionDep) -> NotificationService:
    return NotificationService(session)


def get_drug_service(session: SessionDep, audit: AuditServiceDep) -> DrugService:
    return DrugService(session, audit)


def get_location_service(session: SessionDep) -> StorageLocationService:
    return StorageLocationService(session)


def get_cabinet_service(session: SessionDep) -> CabinetService:
    return CabinetService(session)


def get_schedule_service(session: SessionDep, settings: SettingsDep) -> ScheduleService:
    return ScheduleService(session, settings)


def get_device_service(session: SessionDep, audit: AuditServiceDep) -> DeviceService:
    return DeviceService(session, audit)


def get_telemetry_service(session: SessionDep) -> TelemetryService:
    return TelemetryService(session)


def get_recognition_service(session: SessionDep, settings: SettingsDep) -> RecognitionService:
    return RecognitionService(session, settings)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
ProfileServiceDep = Annotated[HealthProfileService, Depends(get_profile_service)]
NotificationServiceDep = Annotated[NotificationService, Depends(get_notification_service)]
DrugServiceDep = Annotated[DrugService, Depends(get_drug_service)]
LocationServiceDep = Annotated[StorageLocationService, Depends(get_location_service)]
CabinetServiceDep = Annotated[CabinetService, Depends(get_cabinet_service)]
ScheduleServiceDep = Annotated[ScheduleService, Depends(get_schedule_service)]
DeviceServiceDep = Annotated[DeviceService, Depends(get_device_service)]
TelemetryServiceDep = Annotated[TelemetryService, Depends(get_telemetry_service)]
RecognitionServiceDep = Annotated[RecognitionService, Depends(get_recognition_service)]


def get_current_user(
    session: SessionDep,
    tokens: TokenServiceDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> User:
    if credentials is None:
        raise AuthenticationError("not_authenticated")
    payload = tokens.decode_access_token(credentials.credentials)
    user = session.get(User, payload.user_id)
    if user is None:
        raise AuthenticationError("invalid_token")
    if not user.is_active:
        raise AuthenticationError("user_inactive")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role is not UserRole.ADMIN:
        raise PermissionDeniedError("forbidden")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def get_current_device(
    service: DeviceServiceDep,
    device_token: Annotated[str | None, Header(alias=Tokens.DEVICE_HEADER)] = None,
) -> Device:
    if not device_token:
        raise AuthenticationError("invalid_device_token")
    return service.authenticate(device_token)


CurrentDevice = Annotated[Device, Depends(get_current_device)]
