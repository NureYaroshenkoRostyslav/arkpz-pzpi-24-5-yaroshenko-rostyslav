from collections.abc import Callable
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.constants import FieldLength, KineticModel
from app.core.enums import CabinetItemStatus, IntakeStatus, JobName, JobStatus, UserRole
from app.models import (
    CabinetItem,
    Device,
    Drug,
    HealthProfile,
    Intake,
    ItemPlacement,
    JobState,
    Notification,
    Recognition,
    Schedule,
    StorageLocation,
    Telemetry,
    User,
)
from app.schemas.settings import MonitoringSettings
from app.services.intake_planning import IntakePlanner
from app.services.jobs import JobRunner
from app.services.notifications import NotificationPublisher
from app.services.storage import StorageMonitoringService
from tests.conftest import API, local_today


@pytest.fixture
def runner(session_factory: sessionmaker[Session], test_settings: Settings) -> JobRunner:
    return JobRunner(session_factory, test_settings)


@pytest.fixture
def owner(create_user: Callable[..., User]) -> User:
    return create_user("owner@example.com")


def _item(db: Session, owner: User, expiry_days: int = 365, **extra: object) -> CabinetItem:
    drug = Drug(trade_name="Лантус", dosage_form="розчин", storage_temp_min=2, storage_temp_max=8)
    item = CabinetItem(
        owner_id=owner.id,
        drug=drug,
        quantity=Decimal(10),
        unit="шт.",
        expiry_date=local_today() + timedelta(days=expiry_days),
        **extra,
    )
    db.add(item)
    db.flush()
    item.placements = [ItemPlacement(location_id=item.location_id, started_at=item.created_at)]
    db.commit()
    return item


def _intake(db: Session, item: CabinetItem, planned_at: datetime, **extra: object) -> Intake:
    schedule = Schedule(
        cabinet_item_id=item.id,
        dose_amount=Decimal(1),
        dose_unit="шт.",
        intake_times=[time(9)],
        start_date=local_today() - timedelta(days=1),
    )
    db.add(schedule)
    db.flush()
    intake = Intake(schedule_id=schedule.id, planned_at=planned_at, **extra)
    db.add(intake)
    db.commit()
    return intake


def _kinds(db: Session, user: User) -> list[str]:
    stmt = select(Notification.kind).where(Notification.user_id == user.id).order_by(Notification.kind)
    return list(db.scalars(stmt))


def test_due_intake_is_reminded_once(db: Session, runner: JobRunner, owner: User) -> None:
    intake = _intake(db, _item(db, owner), utc_now() - timedelta(minutes=1))

    runner.run_now(JobName.INTAKE_LIFECYCLE)
    runner.run_now(JobName.INTAKE_LIFECYCLE)
    db.refresh(intake)

    assert intake.status is IntakeStatus.REMINDED
    assert _kinds(db, owner) == ["intake_reminder"]


def test_unconfirmed_intake_is_missed_and_caregiver_notified(
    db: Session, runner: JobRunner, owner: User, create_user: Callable[..., User]
) -> None:
    caregiver = create_user("caregiver@example.com", UserRole.CAREGIVER)
    db.add(HealthProfile(owner_id=owner.id, display_name="Мама", is_primary=True, caregiver_id=caregiver.id))
    db.commit()
    planned_at = utc_now() - timedelta(minutes=61)
    intake = _intake(db, _item(db, owner), planned_at, status=IntakeStatus.REMINDED)

    runner.run_now(JobName.INTAKE_LIFECYCLE)
    db.refresh(intake)

    assert intake.status is IntakeStatus.MISSED
    assert _kinds(db, owner) == ["intake_missed"]
    assert _kinds(db, caregiver) == ["caregiver_intake_missed"]


def test_expiry_job_warns_and_removes_expired_item_from_schedule(
    db: Session, runner: JobRunner, owner: User
) -> None:
    expired = _item(db, owner, expiry_days=-1)
    intake = _intake(db, expired, utc_now() + timedelta(hours=5))
    expiring = _item(db, owner, expiry_days=7)
    schedule_id, intake_id = intake.schedule_id, intake.id

    runner.run_now(JobName.EXPIRY_CONTROL)
    runner.run_now(JobName.EXPIRY_CONTROL)
    db.expire_all()

    assert expired.status is CabinetItemStatus.EXPIRED
    assert expiring.status is CabinetItemStatus.ACTIVE
    assert db.scalar(select(Schedule.is_active).where(Schedule.id == schedule_id)) is False
    assert db.scalar(select(func.count()).select_from(Intake).where(Intake.id == intake_id)) == 0
    assert _kinds(db, owner) == ["expired", "expiry_soon"]


def test_storage_risk_and_offline_device_are_reported(
    db: Session,
    runner: JobRunner,
    owner: User,
    client: TestClient,
    login: Callable[[str], dict[str, str]],
) -> None:
    now = utc_now()
    location = StorageLocation(owner_id=owner.id, name="Холодильник")
    db.add(location)
    db.flush()
    _item(db, owner, location_id=location.id, created_at=now - timedelta(days=2))
    device = Device(
        owner_id=owner.id,
        location_id=location.id,
        serial_number="LL-1",
        name="Модуль",
        token_hash="0" * 64,
        last_seen_at=now - timedelta(minutes=11),
    )
    db.add(device)
    db.flush()
    db.add_all(
        Telemetry(
            device_id=device.id,
            location_id=location.id,
            measured_at=now - timedelta(minutes=30 * index),
            temperature_c=Decimal(12),
        )
        for index in range(1, 11)
    )
    db.commit()

    for name in (JobName.STORAGE_RISK, JobName.DEVICE_MONITORING):
        runner.run_now(name)
        runner.run_now(name)
    response = client.get(f"{API}/locations/{location.id}/risk", headers=login("owner@example.com"))
    risk = response.json()["items"][0]

    assert _kinds(db, owner) == ["device_offline", "storage_risk"]
    assert risk["risk"] == "reduced_efficacy"
    assert float(risk["mkt_24h_c"]) == pytest.approx(12)
    assert float(risk["hours_above_limit"]) == 4.5


def test_old_photos_are_removed(db: Session, runner: JobRunner, owner: User, test_settings: Settings) -> None:
    photo = test_settings.upload_dir / "old.jpg"
    photo.parent.mkdir(parents=True, exist_ok=True)
    photo.write_bytes(b"x")
    recognition = Recognition(
        user_id=owner.id, image_path=photo.name, created_at=utc_now() - timedelta(days=31)
    )
    db.add(recognition)
    db.commit()

    state = runner.run_now(JobName.PHOTO_RETENTION)
    db.refresh(recognition)

    assert state.processed == 1
    assert recognition.image_path is None
    assert not photo.exists()


def test_due_jobs_run_by_interval(runner: JobRunner, test_settings: Settings) -> None:
    first, second = runner.run_due(), runner.run_due()

    assert set(first) == set(JobName)
    assert second == []
    assert all(state.status is JobStatus.SUCCEEDED for state in runner.list_states())
    assert len(list(test_settings.backup_dir.glob("*.zip"))) == 1


def test_storage_risk_is_repeated_after_reminder_period(db: Session, owner: User) -> None:
    now = utc_now()
    location = StorageLocation(owner_id=owner.id, name="Холодильник")
    device = Device(
        owner_id=owner.id, location=location, serial_number="LL-1", name="Модуль", token_hash="0" * 64
    )
    db.add(device)
    db.flush()
    _item(db, owner, location_id=location.id, created_at=now - timedelta(days=2))
    db.add_all(
        Telemetry(
            device_id=device.id,
            location_id=location.id,
            measured_at=now - timedelta(minutes=index),
            temperature_c=Decimal(12),
        )
        for index in range(3)
    )
    db.flush()
    service = StorageMonitoringService(db, MonitoringSettings(), NotificationPublisher(db))
    period = timedelta(days=KineticModel.RISK_REMINDER_DAYS)

    assert [service.notify_risks(moment) for moment in (now, now, now + period)] == [1, 0, 1]


def test_long_drug_name_does_not_block_reminders(db: Session, runner: JobRunner, owner: User) -> None:
    item = _item(db, owner)
    item.drug.trade_name = "Д" * FieldLength.TITLE
    _intake(db, item, utc_now() - timedelta(minutes=1))
    _intake(db, _item(db, owner), utc_now() - timedelta(minutes=1))

    state = runner.run_now(JobName.INTAKE_LIFECYCLE)
    titles = db.scalars(select(Notification.title)).all()

    assert (state.status, state.processed) == (JobStatus.SUCCEEDED, 2)
    assert max(len(title) for title in titles) == FieldLength.TITLE


def test_former_caregiver_is_not_notified(
    db: Session, runner: JobRunner, owner: User, create_user: Callable[..., User]
) -> None:
    former = create_user("former@example.com", UserRole.USER)
    db.add(HealthProfile(owner_id=owner.id, display_name="Мама", is_primary=True, caregiver_id=former.id))
    _intake(db, _item(db, owner), utc_now() - timedelta(minutes=61), status=IntakeStatus.REMINDED)

    runner.run_now(JobName.INTAKE_LIFECYCLE)

    assert _kinds(db, owner) == ["intake_missed"]
    assert _kinds(db, former) == []


@pytest.mark.parametrize(
    ("status", "age", "expected"),
    [
        (JobStatus.SUCCEEDED, timedelta(hours=1), False),
        (JobStatus.FAILED, timedelta(hours=1), True),
        (JobStatus.RUNNING, timedelta(hours=1), True),
        (JobStatus.FAILED, timedelta(minutes=1), False),
    ],
)
def test_unfinished_job_is_retried_before_interval(
    db: Session, runner: JobRunner, status: JobStatus, age: timedelta, expected: bool
) -> None:
    started_at = utc_now() - age
    db.add(JobState(name=JobName.DATABASE_BACKUP.value, status=status, started_at=started_at, processed=0))
    db.commit()

    assert (JobName.DATABASE_BACKUP in runner.run_due()) is expected


def test_taken_dose_is_not_planned_again_after_schedule_change(db: Session, owner: User) -> None:
    day = local_today() + timedelta(days=1)
    now = datetime.combine(day, time(9, 30), tzinfo=ZoneInfo(owner.timezone))
    item = _item(db, owner)
    intake = _intake(db, item, now - timedelta(minutes=30), status=IntakeStatus.TAKEN)
    schedule = intake.schedule
    planner = IntakePlanner(db, horizon_days=1)

    schedule.intake_times = [time(21)]
    planner.replan(owner, schedule, now)
    planned = db.scalars(select(Intake.planned_at).where(Intake.status == IntakeStatus.PLANNED)).all()

    assert [moment.astimezone(now.tzinfo).date() for moment in planned] == [day + timedelta(days=1)]
