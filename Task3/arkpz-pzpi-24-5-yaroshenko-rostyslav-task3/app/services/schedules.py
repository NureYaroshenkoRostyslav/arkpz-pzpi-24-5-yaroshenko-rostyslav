import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.constants import IntakeRules
from app.core.enums import CabinetItemStatus, IntakeStatus, NotificationKind
from app.core.exceptions import DomainValidationError, NotFoundError
from app.domain.intakes import adherence_rate, days_of_supply
from app.models import CabinetItem, Intake, Schedule, User
from app.repositories.base import PageResult
from app.repositories.cabinet import CabinetItemRepository, IntakeRepository, ScheduleRepository
from app.repositories.users import HealthProfileRepository
from app.schemas.cabinet import AdherenceRead, ScheduleCreate, ScheduleUpdate
from app.services.base import BaseService
from app.services.intake_planning import IntakePlanner
from app.services.notifications import NotificationPublisher
from app.services.quotas import QuotaService
from app.services.settings import load_system_config


class ScheduleService(BaseService):
    def __init__(
        self, session: Session, settings: Settings, quotas: QuotaService, publisher: NotificationPublisher
    ) -> None:
        super().__init__(session)
        self._schedules = ScheduleRepository(session)
        self._intakes = IntakeRepository(session)
        self._items = CabinetItemRepository(session)
        self._profiles = HealthProfileRepository(session)
        self._horizon_days = settings.schedule_horizon_days
        self._planner = IntakePlanner(session, settings.schedule_horizon_days)
        self._quotas = quotas
        self._publisher = publisher

    def list(self, owner: User, active_only: bool, limit: int, offset: int) -> PageResult[Schedule]:
        return self._schedules.list_owned(owner.id, active_only, limit, offset)

    def get(self, owner: User, schedule_id: uuid.UUID) -> Schedule:
        schedule = self._schedules.get_owned(schedule_id, owner.id)
        if schedule is None:
            raise NotFoundError("schedule")
        return schedule

    def create(self, owner: User, data: ScheduleCreate) -> Schedule:
        item = self._items.get_owned(data.cabinet_item_id, owner.id)
        if item is None:
            raise NotFoundError("cabinet_item")
        if data.profile_id is not None and self._profiles.get_owned(data.profile_id, owner.id) is None:
            raise NotFoundError("health_profile")
        self._ensure_usable(owner, item)
        self._quotas.ensure_can_schedule(owner, item.drug_id)
        schedule = self._schedules.add(Schedule(cabinet_item=item, **data.model_dump()))
        self._planner.plan(owner, schedule, utc_now())
        self._commit()
        return schedule

    def update(self, owner: User, schedule_id: uuid.UUID, data: ScheduleUpdate) -> Schedule:
        schedule = self.get(owner, schedule_id)
        if data.is_active and not schedule.is_active:
            self._ensure_usable(owner, schedule.cabinet_item)
            self._quotas.ensure_can_schedule(owner, schedule.cabinet_item.drug_id)
        self._apply_changes(schedule, data)
        if schedule.end_date is not None and schedule.end_date < schedule.start_date:
            raise DomainValidationError("invalid_date_range")
        if data.intake_times is not None:
            schedule.intake_times = sorted(set(data.intake_times))
        self._planner.replan(owner, schedule, utc_now())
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

        rules = load_system_config(self._session).intakes
        now = utc_now()
        if status is IntakeStatus.SNOOZED:
            if intake.snooze_count >= rules.max_snoozes:
                raise DomainValidationError("snooze_limit_reached", limit=rules.max_snoozes)
            intake.snooze_count += 1
            intake.snoozed_until = max(now, intake.planned_at) + timedelta(minutes=rules.snooze_minutes)
        elif status is IntakeStatus.TAKEN:
            intake.taken_at = now
            item = self._items.lock(intake.schedule.cabinet_item)
            item.quantity = max(item.quantity - intake.schedule.dose_amount, Decimal(0))
            self._warn_if_low_stock(owner, item, rules.low_stock_days)
        intake.status = status
        self._commit()
        return intake

    def adherence(
        self,
        owner: User,
        date_from: datetime | None,
        date_to: datetime | None,
        profile_id: uuid.UUID | None,
    ) -> AdherenceRead:
        if profile_id is not None and self._profiles.get_owned(profile_id, owner.id) is None:
            raise NotFoundError("health_profile")
        now = utc_now()
        end = min(date_to or now, now)
        start = date_from or end - timedelta(days=IntakeRules.ADHERENCE_PERIOD_DAYS)
        if start > end:
            raise DomainValidationError("invalid_date_range")
        counts = self._intakes.count_by_status(owner.id, start, end, profile_id)
        planned, taken = sum(counts.values()), counts.get(IntakeStatus.TAKEN, 0)
        return AdherenceRead(
            date_from=start,
            date_to=end,
            planned=planned,
            taken=taken,
            missed=counts.get(IntakeStatus.MISSED, 0),
            adherence_percent=adherence_rate(taken, planned),
        )

    def _warn_if_low_stock(self, owner: User, item: CabinetItem, threshold_days: int) -> None:
        today = utc_now().astimezone(ZoneInfo(owner.timezone)).date()
        daily_dose = sum(
            (
                schedule.dose_amount * len(schedule.intake_times)
                for schedule in self._schedules.list_running_for_item(item.id, today)
            ),
            Decimal(0),
        )
        days_left = days_of_supply(item.quantity, daily_dose)
        if days_left is not None and days_left < threshold_days:
            self._publisher.publish(
                owner,
                NotificationKind.LOW_STOCK,
                f"{item.id}:{today}",
                drug=item.drug.trade_name,
                quantity=f"{item.quantity.normalize():f} {item.unit}",
            )

    @staticmethod
    def _ensure_usable(owner: User, item: CabinetItem) -> None:
        today = utc_now().astimezone(ZoneInfo(owner.timezone)).date()
        if item.status is not CabinetItemStatus.ACTIVE or item.expiry_date < today:
            raise DomainValidationError("cabinet_item_not_usable")
