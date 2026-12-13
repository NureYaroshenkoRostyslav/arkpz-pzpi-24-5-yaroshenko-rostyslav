import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.constants import IntakeRules
from app.core.enums import IntakeStatus
from app.core.exceptions import DomainValidationError, NotFoundError
from app.models import Intake, Schedule, User
from app.repositories.base import PageResult
from app.repositories.cabinet import CabinetItemRepository, IntakeRepository, ScheduleRepository
from app.repositories.users import HealthProfileRepository
from app.schemas.cabinet import ScheduleCreate, ScheduleUpdate
from app.services.base import BaseService


def build_intake_moments(
    intake_times: Sequence[time],
    start_date: date,
    end_date: date | None,
    timezone: str,
    now: datetime,
    horizon_days: int,
) -> list[datetime]:
    zone = ZoneInfo(timezone)
    today_local = now.astimezone(zone).date()
    first_day = max(start_date, today_local)
    last_day = today_local + timedelta(days=horizon_days)
    if end_date is not None:
        last_day = min(last_day, end_date)

    moments: list[datetime] = []
    day = first_day
    while day <= last_day:
        for moment_time in intake_times:
            moment = datetime.combine(day, moment_time, tzinfo=zone).astimezone(UTC)
            if moment > now:
                moments.append(moment)
        day += timedelta(days=1)
    return moments


class ScheduleService(BaseService):
    def __init__(self, session: Session, settings: Settings) -> None:
        super().__init__(session)
        self._schedules = ScheduleRepository(session)
        self._intakes = IntakeRepository(session)
        self._items = CabinetItemRepository(session)
        self._profiles = HealthProfileRepository(session)
        self._horizon_days = settings.schedule_horizon_days

    def list(self, owner: User, active_only: bool, limit: int, offset: int) -> PageResult[Schedule]:
        return self._schedules.list_owned(owner.id, active_only, limit, offset)

    def get(self, owner: User, schedule_id: uuid.UUID) -> Schedule:
        schedule = self._schedules.get_owned(schedule_id, owner.id)
        if schedule is None:
            raise NotFoundError("schedule")
        return schedule

    def create(self, owner: User, data: ScheduleCreate) -> Schedule:
        if self._items.get_owned(data.cabinet_item_id, owner.id) is None:
            raise NotFoundError("cabinet_item")
        if data.profile_id is not None and self._profiles.get_owned(data.profile_id, owner.id) is None:
            raise NotFoundError("health_profile")
        schedule = self._schedules.add(Schedule(**data.model_dump()))
        self._plan_intakes(owner, schedule)
        self._commit()
        return schedule

    def update(self, owner: User, schedule_id: uuid.UUID, data: ScheduleUpdate) -> Schedule:
        schedule = self.get(owner, schedule_id)
        self._apply_changes(schedule, data)
        if schedule.end_date is not None and schedule.end_date < schedule.start_date:
            raise DomainValidationError("invalid_date_range")
        if data.intake_times is not None:
            schedule.intake_times = sorted(set(data.intake_times))
        self._intakes.delete_pending_after(schedule.id, utc_now())
        if schedule.is_active:
            self._plan_intakes(owner, schedule)
        self._commit()
        return self._refresh(schedule)

    def delete(self, owner: User, schedule_id: uuid.UUID) -> None:
        self._schedules.delete(self.get(owner, schedule_id))
        self._commit()

    def list_intakes(
        self,
        owner: User,
        date_from: datetime | None,
        date_to: datetime | None,
        status: IntakeStatus | None,
        limit: int,
        offset: int,
    ) -> PageResult[Intake]:
        start = date_from or utc_now() - timedelta(days=1)
        end = date_to or start + timedelta(days=self._horizon_days)
        if start > end:
            raise DomainValidationError("invalid_date_range")
        return self._intakes.list_owned(owner.id, start, end, status, limit, offset)

    def set_intake_status(self, owner: User, intake_id: uuid.UUID, status: IntakeStatus) -> Intake:
        intake = self._intakes.get_owned(intake_id, owner.id)
        if intake is None:
            raise NotFoundError("intake")
        self._intakes.lock(intake)
        if intake.status in IntakeRules.FINAL_STATUSES:
            raise DomainValidationError("intake_already_final")
        if status not in IntakeRules.USER_SETTABLE_STATUSES:
            raise DomainValidationError("invalid_intake_status")

        intake.status = status
        if status is IntakeStatus.SNOOZED:
            intake.snooze_count += 1
        elif status is IntakeStatus.TAKEN:
            intake.taken_at = utc_now()
            item = self._items.lock(intake.schedule.cabinet_item)
            item.quantity = max(item.quantity - intake.schedule.dose_amount, Decimal(0))
        self._commit()
        return intake

    def _plan_intakes(self, owner: User, schedule: Schedule) -> None:
        moments = build_intake_moments(
            schedule.intake_times,
            schedule.start_date,
            schedule.end_date,
            owner.timezone,
            utc_now(),
            self._horizon_days,
        )
        self._intakes.add_planned(schedule.id, moments)
