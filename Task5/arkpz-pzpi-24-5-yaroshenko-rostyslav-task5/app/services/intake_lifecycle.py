from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.constants import JobSchedule
from app.core.enums import IntakeStatus, NotificationKind, UserRole
from app.core.localization import format_moment
from app.models import HealthProfile, Intake, User
from app.repositories.cabinet import IntakeRepository
from app.repositories.users import HealthProfileRepository
from app.schemas.settings import IntakeSettings
from app.services.notifications import NotificationPublisher


class IntakeLifecycleService:
    def __init__(self, session: Session, rules: IntakeSettings, publisher: NotificationPublisher) -> None:
        self._intakes = IntakeRepository(session)
        self._profiles = HealthProfileRepository(session)
        self._rules = rules
        self._publisher = publisher

    def advance(self, now: datetime) -> int:
        return self._mark_missed(now) + self._remind(now)

    def _mark_missed(self, now: datetime) -> int:
        deadline = now - timedelta(minutes=self._rules.missed_after_minutes)
        intakes = self._intakes.lock_unconfirmed(deadline, JobSchedule.BATCH_SIZE)
        for intake in intakes:
            intake.status = IntakeStatus.MISSED
            owner = intake.schedule.cabinet_item.owner
            self._notify(owner, NotificationKind.INTAKE_MISSED, intake)
            profile = self._profile_of(intake)
            caregiver = None if profile is None else _active_caregiver(profile)
            if profile is not None and caregiver is not None:
                self._notify(
                    caregiver,
                    NotificationKind.CAREGIVER_INTAKE_MISSED,
                    intake,
                    patient=profile.display_name,
                )
        self._intakes.flush()
        return len(intakes)

    def _remind(self, now: datetime) -> int:
        intakes = self._intakes.lock_due_for_reminder(now, JobSchedule.BATCH_SIZE)
        for intake in intakes:
            intake.status = IntakeStatus.REMINDED
            self._notify(intake.schedule.cabinet_item.owner, NotificationKind.INTAKE_REMINDER, intake)
        self._intakes.flush()
        return len(intakes)

    def _profile_of(self, intake: Intake) -> HealthProfile | None:
        item = intake.schedule.cabinet_item
        return intake.schedule.profile or item.profile or self._profiles.get_primary(item.owner_id)

    def _notify(self, user: User, kind: NotificationKind, intake: Intake, **extra: object) -> None:
        schedule = intake.schedule
        self._publisher.publish(
            user,
            kind,
            f"{intake.id}:{intake.snooze_count}",
            drug=schedule.cabinet_item.drug.trade_name,
            dose=f"{schedule.dose_amount.normalize():f} {schedule.dose_unit}",
            moment=format_moment(intake.planned_at, user.timezone),
            **extra,
        )


def _active_caregiver(profile: HealthProfile) -> User | None:
    caregiver = profile.caregiver
    if caregiver is None or not caregiver.is_active or caregiver.role is not UserRole.CAREGIVER:
        return None
    return caregiver
