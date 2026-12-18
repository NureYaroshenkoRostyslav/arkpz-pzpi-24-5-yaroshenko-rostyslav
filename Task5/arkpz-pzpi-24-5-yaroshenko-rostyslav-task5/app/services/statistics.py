from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.repositories.system import JobStateRepository, StatisticsRepository
from app.schemas.admin import JobStateRead, SystemStatistics
from app.services.settings import load_system_config


class StatisticsService:
    def __init__(self, session: Session, version: str) -> None:
        self._session = session
        self._statistics = StatisticsRepository(session)
        self._jobs = JobStateRepository(session)
        self._version = version

    def collect(self) -> SystemStatistics:
        rules = load_system_config(self._session).monitoring
        silent_since = utc_now() - timedelta(minutes=rules.offline_after_minutes)
        return SystemStatistics(
            version=self._version,
            database_size_bytes=self._statistics.database_size_bytes(),
            users_by_role=self._statistics.users_by_role(),
            blocked_users=self._statistics.blocked_users(),
            totals=self._statistics.totals(),
            recognitions_by_status=self._statistics.recognitions_by_status(),
            active_alerts=self._statistics.active_alerts(),
            offline_devices=self._statistics.offline_devices(silent_since),
            jobs=[JobStateRead.model_validate(state) for state in self._jobs.list_all()],
        )
