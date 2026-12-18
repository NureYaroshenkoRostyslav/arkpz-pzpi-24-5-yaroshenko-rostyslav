import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.exceptions import PlanLimitError
from app.models import User
from app.repositories.cabinet import RecognitionRepository, ScheduleRepository
from app.repositories.devices import DeviceRepository
from app.repositories.users import UserRepository
from app.schemas.settings import PlanLimits
from app.schemas.users import PlanUsage, UsageCounter
from app.services.settings import load_system_config


class QuotaService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._users = UserRepository(session)
        self._recognitions = RecognitionRepository(session)
        self._schedules = ScheduleRepository(session)
        self._devices = DeviceRepository(session)

    def usage(self, user: User) -> PlanUsage:
        limits = self._limits(user)
        return PlanUsage(
            plan=user.plan,
            recognitions_per_month=UsageCounter(
                used=self._recognitions_this_month(user), limit=limits.recognitions_per_month
            ),
            scheduled_drugs=UsageCounter(
                used=len(self._scheduled_drug_ids(user)), limit=limits.scheduled_drugs
            ),
            devices=UsageCounter(used=self._devices.count_owned(user.id), limit=limits.devices),
        )

    def ensure_can_recognize(self, user: User) -> None:
        self._users.lock(user)
        self._ensure_below(self._recognitions_this_month(user), self._limits(user).recognitions_per_month)

    def ensure_can_schedule(self, user: User, drug_id: uuid.UUID) -> None:
        self._users.lock(user)
        scheduled = self._scheduled_drug_ids(user)
        if drug_id not in scheduled:
            self._ensure_below(len(scheduled), self._limits(user).scheduled_drugs)

    def ensure_can_add_device(self, user: User) -> None:
        self._users.lock(user)
        self._ensure_below(self._devices.count_owned(user.id), self._limits(user).devices)

    def _limits(self, user: User) -> PlanLimits:
        return load_system_config(self._session).plans.limits_for(user.plan)

    def _recognitions_this_month(self, user: User) -> int:
        local_now = utc_now().astimezone(ZoneInfo(user.timezone))
        month_start = datetime(local_now.year, local_now.month, 1, tzinfo=local_now.tzinfo)
        return self._recognitions.count_since(user.id, month_start.astimezone(UTC))

    def _scheduled_drug_ids(self, user: User) -> frozenset[uuid.UUID]:
        today = utc_now().astimezone(ZoneInfo(user.timezone)).date()
        return self._schedules.scheduled_drug_ids(user.id, today)

    @staticmethod
    def _ensure_below(used: int, limit: int | None) -> None:
        if limit is not None and used >= limit:
            raise PlanLimitError("plan_limit_exceeded", limit=limit)
