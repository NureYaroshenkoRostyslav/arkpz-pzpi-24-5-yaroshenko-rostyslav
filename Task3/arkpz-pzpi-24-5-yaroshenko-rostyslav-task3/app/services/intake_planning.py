from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import JobSchedule
from app.domain.intakes import build_intake_moments, local_day_bounds
from app.models import CabinetItem, Schedule, User
from app.repositories.cabinet import IntakeRepository, ScheduleRepository


class IntakePlanner:
    def __init__(self, session: Session, horizon_days: int) -> None:
        self._schedules = ScheduleRepository(session)
        self._intakes = IntakeRepository(session)
        self._horizon_days = horizon_days

    def plan(self, owner: User, schedule: Schedule, now: datetime) -> int:
        expiry_date = schedule.cabinet_item.expiry_date
        last_day = expiry_date if schedule.end_date is None else min(schedule.end_date, expiry_date)
        settled_today = self._intakes.count_settled(
            schedule.id, *local_day_bounds(now, owner.timezone), now=now
        )
        moments = build_intake_moments(
            schedule.intake_times,
            schedule.start_date,
            last_day,
            owner.timezone,
            now,
            self._horizon_days,
            settled_today,
        )
        return self._intakes.add_planned(schedule.id, moments)

    def replan(self, owner: User, schedule: Schedule, now: datetime) -> None:
        self._intakes.delete_pending_after(schedule.id, now)
        if schedule.is_active:
            self.plan(owner, schedule, now)

    def replan_owner(self, owner: User) -> None:
        now = utc_now()
        today = now.astimezone(ZoneInfo(owner.timezone)).date()
        for schedule in self._schedules.list_running(today, owner.id, limit=None, after=None):
            self.replan(owner, schedule, now)

    def replan_item(self, owner: User, item: CabinetItem) -> None:
        now = utc_now()
        today = now.astimezone(ZoneInfo(owner.timezone)).date()
        for schedule in self._schedules.list_running_for_item(item.id, today):
            self.replan(owner, schedule, now)

    def stop_item(self, item: CabinetItem, now: datetime) -> None:
        self._intakes.delete_upcoming_for_item(item.id, now)
        self._schedules.deactivate_for_item(item.id)

    def extend_all(self, now: datetime) -> int:
        planned, last_id = 0, None
        while batch := self._schedules.list_running(
            now.date(), owner_id=None, limit=JobSchedule.BATCH_SIZE, after=last_id
        ):
            planned += sum(self.plan(schedule.cabinet_item.owner, schedule, now) for schedule in batch)
            last_id = batch[-1].id
        return planned
