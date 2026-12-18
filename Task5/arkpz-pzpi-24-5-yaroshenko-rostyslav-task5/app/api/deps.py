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
from app.db.session import build_session_factory, get_session
from app.domain.simplification import GlossarySimplifier, TextSimplifier
from app.integrations.mqtt import MqttConfigPublisher
from app.integrations.vision import PackageReader, TesseractPackageReader
from app.models import Device, User
from app.resources import load_glossary
from app.schemas.common import PageParams
from app.schemas.settings import SystemConfig
from app.services.accounts import AccountService
from app.services.audit import AuditService
from app.services.auth import AuthService
from app.services.backups import BackupService
from app.services.cabinet import CabinetService, StorageLocationService
from app.services.catalog_transfer import CatalogTransferService
from app.services.certificates import CertificateService
from app.services.device_gateway import ConfigPublisher, DeviceConfigDistributor, NullConfigPublisher
from app.services.devices import DeviceService, TelemetryService
from app.services.drugs import DrugService
from app.services.incidents import IncidentService
from app.services.instructions import InstructionService
from app.services.intake_planning import IntakePlanner
from app.services.jobs import JobRunner
from app.services.notifications import NotificationPublisher
from app.services.quotas import QuotaService
from app.services.recognitions import RecognitionService
from app.services.schedules import ScheduleService
from app.services.settings import SystemSettingService, load_system_config
from app.services.statistics import StatisticsService
from app.services.storage import StorageMonitoringService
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


def get_quota_service(session: SessionDep) -> QuotaService:
    return QuotaService(session)


def get_publisher(session: SessionDep) -> NotificationPublisher:
    return NotificationPublisher(session)


def get_intake_planner(session: SessionDep, settings: SettingsDep) -> IntakePlanner:
    return IntakePlanner(session, settings.schedule_horizon_days)


def get_system_config(session: SessionDep) -> SystemConfig:
    return load_system_config(session)


@lru_cache
def get_text_simplifier() -> TextSimplifier:
    return GlossarySimplifier(load_glossary())


def get_package_reader(settings: SettingsDep) -> PackageReader:
    return TesseractPackageReader(settings.tesseract_cmd)


QuotaServiceDep = Annotated[QuotaService, Depends(get_quota_service)]
PublisherDep = Annotated[NotificationPublisher, Depends(get_publisher)]
IntakePlannerDep = Annotated[IntakePlanner, Depends(get_intake_planner)]
SystemConfigDep = Annotated[SystemConfig, Depends(get_system_config)]
TextSimplifierDep = Annotated[TextSimplifier, Depends(get_text_simplifier)]
PackageReaderDep = Annotated[PackageReader, Depends(get_package_reader)]


def get_user_service(
    session: SessionDep, hasher: HasherDep, audit: AuditServiceDep, planner: IntakePlannerDep
) -> UserService:
    return UserService(session, hasher, audit, planner)


def get_account_service(
    session: SessionDep, hasher: HasherDep, audit: AuditServiceDep, settings: SettingsDep
) -> AccountService:
    return AccountService(session, hasher, audit, settings.upload_dir)


def get_profile_service(session: SessionDep, audit: AuditServiceDep) -> HealthProfileService:
    return HealthProfileService(session, audit)


def get_notification_service(session: SessionDep) -> NotificationService:
    return NotificationService(session)


def get_drug_service(session: SessionDep, audit: AuditServiceDep) -> DrugService:
    return DrugService(session, audit)


def get_instruction_service(session: SessionDep, simplifier: TextSimplifierDep) -> InstructionService:
    return InstructionService(session, simplifier)


def get_location_service(session: SessionDep) -> StorageLocationService:
    return StorageLocationService(session)


def get_cabinet_service(session: SessionDep, planner: IntakePlannerDep) -> CabinetService:
    return CabinetService(session, planner)


def get_schedule_service(
    session: SessionDep, settings: SettingsDep, quotas: QuotaServiceDep, publisher: PublisherDep
) -> ScheduleService:
    return ScheduleService(session, settings, quotas, publisher)


def get_device_service(session: SessionDep, audit: AuditServiceDep, quotas: QuotaServiceDep) -> DeviceService:
    return DeviceService(session, audit, quotas)


def get_storage_service(
    session: SessionDep, config: SystemConfigDep, publisher: PublisherDep
) -> StorageMonitoringService:
    return StorageMonitoringService(session, config.monitoring, publisher)


StorageServiceDep = Annotated[StorageMonitoringService, Depends(get_storage_service)]


def get_telemetry_service(
    session: SessionDep, config: SystemConfigDep, storage: StorageServiceDep, publisher: PublisherDep
) -> TelemetryService:
    incidents = IncidentService(session, config.monitoring, publisher)
    return TelemetryService(session, config.monitoring, storage, incidents, publisher)


def get_recognition_service(
    session: SessionDep, settings: SettingsDep, quotas: QuotaServiceDep, reader: PackageReaderDep
) -> RecognitionService:
    return RecognitionService(session, settings, quotas, reader)


def get_system_setting_service(session: SessionDep, audit: AuditServiceDep) -> SystemSettingService:
    return SystemSettingService(session, audit)


def get_catalog_transfer_service(session: SessionDep, audit: AuditServiceDep) -> CatalogTransferService:
    return CatalogTransferService(session, audit)


def get_backup_service(session: SessionDep, settings: SettingsDep) -> BackupService:
    return BackupService(session, settings.backup_dir)


def get_certificate_service(session: SessionDep, audit: AuditServiceDep) -> CertificateService:
    return CertificateService(session, audit)


def get_statistics_service(session: SessionDep, settings: SettingsDep) -> StatisticsService:
    return StatisticsService(session, settings.app_version)


def get_job_runner(session: SessionDep, settings: SettingsDep) -> JobRunner:
    return JobRunner(build_session_factory(session.get_bind().engine), settings)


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


def get_config_publisher(settings: SettingsDep) -> ConfigPublisher:
    if not settings.mqtt_host:
        return NullConfigPublisher()
    return MqttConfigPublisher(settings)


def get_config_distributor(
    telemetry: TelemetryServiceDep, publisher: Annotated[ConfigPublisher, Depends(get_config_publisher)]
) -> DeviceConfigDistributor:
    return DeviceConfigDistributor(telemetry, publisher)


ConfigDistributorDep = Annotated[DeviceConfigDistributor, Depends(get_config_distributor)]
RecognitionServiceDep = Annotated[RecognitionService, Depends(get_recognition_service)]
AccountServiceDep = Annotated[AccountService, Depends(get_account_service)]
InstructionServiceDep = Annotated[InstructionService, Depends(get_instruction_service)]
SystemSettingServiceDep = Annotated[SystemSettingService, Depends(get_system_setting_service)]
CatalogTransferServiceDep = Annotated[CatalogTransferService, Depends(get_catalog_transfer_service)]
BackupServiceDep = Annotated[BackupService, Depends(get_backup_service)]
CertificateServiceDep = Annotated[CertificateService, Depends(get_certificate_service)]
StatisticsServiceDep = Annotated[StatisticsService, Depends(get_statistics_service)]
JobRunnerDep = Annotated[JobRunner, Depends(get_job_runner)]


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
