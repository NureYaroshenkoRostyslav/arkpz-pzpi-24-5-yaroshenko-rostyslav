import logging
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.constants import JobSchedule
from app.core.enums import JobName, JobStatus
from app.core.exceptions import ConflictError
from app.models import JobState
from app.repositories.system import JobStateRepository
from app.services.backups import BackupService
from app.services.certificates import CertificateService
from app.services.devices import DeviceMonitor
from app.services.expiry import ExpiryService
from app.services.intake_lifecycle import IntakeLifecycleService
from app.services.intake_planning import IntakePlanner
from app.services.notifications import NotificationPublisher
from app.services.recognitions import PhotoRetentionService
from app.services.settings import load_system_config
from app.services.storage import StorageMonitoringService

logger = logging.getLogger(__name__)

JobHandler = Callable[[Session, datetime], int]


class JobRunner:
    def __init__(self, session_factory: sessionmaker[Session], settings: Settings) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._handlers: dict[JobName, JobHandler] = {
            JobName.INTAKE_LIFECYCLE: self._advance_intakes,
            JobName.INTAKE_PLANNING: self._extend_plans,
            JobName.EXPIRY_CONTROL: self._check_expiry,
            JobName.DEVICE_MONITORING: self._monitor_devices,
            JobName.STORAGE_RISK: self._assess_storage,
            JobName.CERTIFICATE_EXPIRY: self._check_certificates,
            JobName.PHOTO_RETENTION: self._purge_photos,
            JobName.DATABASE_BACKUP: self._create_backup,
        }

    def list_states(self) -> Sequence[JobState]:
        with self._session_factory() as session:
            return JobStateRepository(session).list_all()

    def run_due(self) -> list[JobName]:
        started = []
        for name in JobName:
            with self._exclusive(name) as acquired:
                if acquired and self._is_due(name):
                    self._execute(name)
                    started.append(name)
        return started

    def run_now(self, name: JobName) -> JobState:
        with self._exclusive(name) as acquired:
            if not acquired:
                raise ConflictError("job_already_running")
            return self._execute(name)

    @contextmanager
    def _exclusive(self, name: JobName) -> Iterator[bool]:
        key = func.hashtext(name.value)
        with self._session_factory() as session:
            lock = select(func.pg_try_advisory_xact_lock(JobSchedule.LOCK_NAMESPACE, key))
            yield bool(session.scalar(lock))

    def _is_due(self, name: JobName) -> bool:
        with self._session_factory() as session:
            state = JobStateRepository(session).get(name.value)
            if state is None:
                return True
            interval = JobSchedule.INTERVALS[name]
            delay = (
                interval if state.status is JobStatus.SUCCEEDED else min(interval, JobSchedule.RETRY_DELAY)
            )
            return utc_now() - state.started_at >= delay

    def _execute(self, name: JobName) -> JobState:
        state = JobState(
            name=name.value,
            status=JobStatus.RUNNING,
            started_at=utc_now(),
            finished_at=None,
            processed=0,
            error=None,
        )
        state = self._save(state)
        try:
            with self._session_factory.begin() as session:
                state.processed = self._handlers[name](session, state.started_at)
            state.status = JobStatus.SUCCEEDED
        except Exception as error:
            logger.exception("Job %s failed", name.value)
            state.status = JobStatus.FAILED
            state.error = type(error).__name__
        state.finished_at = utc_now()
        return self._save(state)

    def _save(self, state: JobState) -> JobState:
        with self._session_factory.begin() as session:
            return session.merge(state)

    def _planner(self, session: Session) -> IntakePlanner:
        return IntakePlanner(session, self._settings.schedule_horizon_days)

    def _advance_intakes(self, session: Session, now: datetime) -> int:
        rules = load_system_config(session).intakes
        return IntakeLifecycleService(session, rules, NotificationPublisher(session)).advance(now)

    def _extend_plans(self, session: Session, now: datetime) -> int:
        return self._planner(session).extend_all(now)

    def _check_expiry(self, session: Session, now: datetime) -> int:
        rules = load_system_config(session).expiry
        publisher = NotificationPublisher(session)
        return ExpiryService(session, rules, publisher, self._planner(session)).check(now)

    def _monitor_devices(self, session: Session, now: datetime) -> int:
        rules = load_system_config(session).monitoring
        return DeviceMonitor(session, rules, NotificationPublisher(session)).notify_offline(now)

    def _assess_storage(self, session: Session, now: datetime) -> int:
        rules = load_system_config(session).monitoring
        return StorageMonitoringService(session, rules, NotificationPublisher(session)).notify_risks(now)

    def _check_certificates(self, session: Session, now: datetime) -> int:
        return CertificateService.notify_expiring(session, NotificationPublisher(session), now)

    def _purge_photos(self, session: Session, now: datetime) -> int:
        rules = load_system_config(session).retention
        return PhotoRetentionService(session, self._settings.upload_dir, rules).purge(now)

    def _create_backup(self, session: Session, _: datetime) -> int:
        service = BackupService(session, self._settings.backup_dir)
        service.write_archive()
        service.remove_outdated(load_system_config(session).backups.keep_files)
        return 1
