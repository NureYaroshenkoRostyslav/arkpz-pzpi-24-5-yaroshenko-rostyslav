import uuid
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import ColumnElement, and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload

from app.core.constants import IntakeRules
from app.core.enums import CabinetItemStatus, IntakeStatus
from app.models import CabinetItem, Intake, ItemPlacement, Recognition, Schedule, StorageLocation
from app.repositories.base import OwnedRepository, PageResult, SQLAlchemyRepository


def _running(today: date) -> tuple[ColumnElement[bool], ...]:
    return (
        Schedule.is_active.is_(True),
        or_(Schedule.end_date.is_(None), Schedule.end_date >= today),
    )


class StorageLocationRepository(OwnedRepository[StorageLocation]):
    model = StorageLocation

    def get_by_name(self, owner_id: uuid.UUID, name: str) -> StorageLocation | None:
        stmt = select(StorageLocation).where(
            StorageLocation.owner_id == owner_id, StorageLocation.name == name
        )
        return self._session.scalar(stmt)


class CabinetItemRepository(OwnedRepository[CabinetItem]):
    model = CabinetItem

    def search(
        self,
        owner_id: uuid.UUID,
        status: CabinetItemStatus | None,
        location_id: uuid.UUID | None,
        expires_before: date | None,
        limit: int,
        offset: int,
    ) -> PageResult[CabinetItem]:
        stmt = (
            select(CabinetItem)
            .where(CabinetItem.owner_id == owner_id)
            .order_by(CabinetItem.expiry_date, CabinetItem.created_at, CabinetItem.id)
        )
        if status is not None:
            stmt = stmt.where(CabinetItem.status == status)
        if location_id is not None:
            stmt = stmt.where(CabinetItem.location_id == location_id)
        if expires_before is not None:
            stmt = stmt.where(CabinetItem.expiry_date <= expires_before)
        return self._paginate(stmt, limit, offset)

    def list_active_in_location(self, location_id: uuid.UUID) -> Sequence[CabinetItem]:
        stmt = (
            select(CabinetItem)
            .where(
                CabinetItem.location_id == location_id,
                CabinetItem.status == CabinetItemStatus.ACTIVE,
            )
            .order_by(CabinetItem.created_at, CabinetItem.id)
        )
        return self._session.scalars(stmt).unique().all()

    def lock_expiring(
        self, expires_before: date, limit: int, after: uuid.UUID | None
    ) -> Sequence[CabinetItem]:
        stmt = (
            select(CabinetItem)
            .options(joinedload(CabinetItem.owner, innerjoin=True))
            .where(
                CabinetItem.status == CabinetItemStatus.ACTIVE,
                CabinetItem.expiry_date <= expires_before,
            )
            .order_by(CabinetItem.id)
            .limit(limit)
            .with_for_update(of=CabinetItem, skip_locked=True)
        )
        if after is not None:
            stmt = stmt.where(CabinetItem.id > after)
        return self._session.scalars(stmt).unique().all()


class ItemPlacementRepository(SQLAlchemyRepository[ItemPlacement]):
    model = ItemPlacement

    def move(self, item_id: uuid.UUID, location_id: uuid.UUID | None, now: datetime) -> None:
        self._session.execute(
            update(ItemPlacement)
            .where(ItemPlacement.cabinet_item_id == item_id, ItemPlacement.ended_at.is_(None))
            .values(ended_at=now)
        )
        if location_id is not None:
            self.add(ItemPlacement(cabinet_item_id=item_id, location_id=location_id, started_at=now))


class ScheduleRepository(SQLAlchemyRepository[Schedule]):
    model = Schedule

    def get_owned(self, schedule_id: uuid.UUID, owner_id: uuid.UUID) -> Schedule | None:
        stmt = (
            select(Schedule)
            .join(CabinetItem, CabinetItem.id == Schedule.cabinet_item_id)
            .where(Schedule.id == schedule_id, CabinetItem.owner_id == owner_id)
        )
        return self._one_or_none(stmt)

    def list_owned(
        self, owner_id: uuid.UUID, active_only: bool, limit: int, offset: int
    ) -> PageResult[Schedule]:
        stmt = (
            select(Schedule)
            .join(CabinetItem, CabinetItem.id == Schedule.cabinet_item_id)
            .where(CabinetItem.owner_id == owner_id)
            .order_by(Schedule.start_date.desc(), Schedule.created_at.desc(), Schedule.id)
        )
        if active_only:
            stmt = stmt.where(Schedule.is_active.is_(True))
        return self._paginate(stmt, limit, offset)

    def list_running_for_item(self, item_id: uuid.UUID, today: date) -> Sequence[Schedule]:
        stmt = select(Schedule).where(Schedule.cabinet_item_id == item_id, *_running(today))
        return self._session.scalars(stmt).unique().all()

    def list_running(
        self, today: date, owner_id: uuid.UUID | None, limit: int | None, after: uuid.UUID | None
    ) -> Sequence[Schedule]:
        stmt = (
            select(Schedule)
            .join(CabinetItem, CabinetItem.id == Schedule.cabinet_item_id)
            .options(
                joinedload(Schedule.cabinet_item, innerjoin=True).joinedload(
                    CabinetItem.owner, innerjoin=True
                )
            )
            .where(*_running(today))
            .order_by(Schedule.id)
            .limit(limit)
        )
        if owner_id is not None:
            stmt = stmt.where(CabinetItem.owner_id == owner_id)
        if after is not None:
            stmt = stmt.where(Schedule.id > after)
        return self._session.scalars(stmt).unique().all()

    def scheduled_drug_ids(self, owner_id: uuid.UUID, today: date) -> frozenset[uuid.UUID]:
        stmt = (
            select(CabinetItem.drug_id)
            .join(Schedule, Schedule.cabinet_item_id == CabinetItem.id)
            .where(CabinetItem.owner_id == owner_id, *_running(today))
            .distinct()
        )
        return frozenset(self._session.scalars(stmt))

    def deactivate_for_item(self, item_id: uuid.UUID) -> None:
        self._session.execute(
            update(Schedule).where(Schedule.cabinet_item_id == item_id).values(is_active=False)
        )


class IntakeRepository(SQLAlchemyRepository[Intake]):
    model = Intake

    def add_planned(self, schedule_id: uuid.UUID, planned_times: Sequence[datetime]) -> int:
        if not planned_times:
            return 0
        rows = [
            {
                "id": uuid.uuid4(),
                "schedule_id": schedule_id,
                "planned_at": moment,
                "status": IntakeStatus.PLANNED.value,
                "snooze_count": 0,
            }
            for moment in planned_times
        ]
        stmt = (
            insert(Intake)
            .values(rows)
            .on_conflict_do_nothing(index_elements=[Intake.schedule_id, Intake.planned_at])
            .returning(Intake.id)
        )
        return len(self._session.scalars(stmt).all())

    def delete_pending_after(self, schedule_id: uuid.UUID, moment: datetime) -> None:
        self._session.execute(
            delete(Intake).where(
                Intake.schedule_id == schedule_id,
                Intake.planned_at > moment,
                Intake.status.not_in(IntakeRules.FINAL_STATUSES),
            )
        )

    def delete_upcoming_for_item(self, item_id: uuid.UUID, moment: datetime) -> None:
        schedule_ids = select(Schedule.id).where(Schedule.cabinet_item_id == item_id)
        self._session.execute(
            delete(Intake).where(
                Intake.schedule_id.in_(schedule_ids),
                func.greatest(Intake.planned_at, Intake.snoozed_until) > moment,
                Intake.status.not_in(IntakeRules.FINAL_STATUSES),
            )
        )

    def count_settled(
        self, schedule_id: uuid.UUID, date_from: datetime, date_to: datetime, now: datetime
    ) -> int:
        stmt = select(func.count()).where(
            Intake.schedule_id == schedule_id,
            Intake.planned_at >= date_from,
            Intake.planned_at < date_to,
            or_(
                Intake.status == IntakeStatus.TAKEN,
                and_(Intake.status != IntakeStatus.MISSED, Intake.planned_at <= now),
            ),
        )
        return self._session.scalar(stmt) or 0

    def lock_unconfirmed(self, deadline: datetime, limit: int) -> Sequence[Intake]:
        return self._lock_due(
            [
                Intake.status.not_in(IntakeRules.FINAL_STATUSES),
                func.coalesce(Intake.snoozed_until, Intake.planned_at) <= deadline,
            ],
            limit,
        )

    def lock_due_for_reminder(self, now: datetime, limit: int) -> Sequence[Intake]:
        return self._lock_due(
            [
                or_(
                    and_(Intake.status == IntakeStatus.PLANNED, Intake.planned_at <= now),
                    and_(Intake.status == IntakeStatus.SNOOZED, Intake.snoozed_until <= now),
                )
            ],
            limit,
        )

    def _lock_due(self, conditions: Sequence[ColumnElement[bool]], limit: int) -> Sequence[Intake]:
        item = joinedload(Intake.schedule, innerjoin=True).joinedload(Schedule.cabinet_item, innerjoin=True)
        stmt = (
            select(Intake)
            .options(item.joinedload(CabinetItem.owner, innerjoin=True))
            .where(*conditions)
            .order_by(Intake.planned_at, Intake.id)
            .limit(limit)
            .with_for_update(of=Intake, skip_locked=True)
        )
        return self._session.scalars(stmt).unique().all()

    def count_by_status(
        self,
        owner_id: uuid.UUID,
        date_from: datetime,
        date_to: datetime,
        profile_id: uuid.UUID | None,
    ) -> dict[IntakeStatus, int]:
        stmt = (
            select(Intake.status, func.count())
            .join(Schedule, Schedule.id == Intake.schedule_id)
            .join(CabinetItem, CabinetItem.id == Schedule.cabinet_item_id)
            .where(
                CabinetItem.owner_id == owner_id,
                Intake.planned_at >= date_from,
                Intake.planned_at < date_to,
            )
            .group_by(Intake.status)
        )
        if profile_id is not None:
            stmt = stmt.where(func.coalesce(Schedule.profile_id, CabinetItem.profile_id) == profile_id)
        return {status: int(total) for status, total in self._session.execute(stmt)}

    def get_owned(self, intake_id: uuid.UUID, owner_id: uuid.UUID) -> Intake | None:
        stmt = (
            select(Intake)
            .join(Schedule, Schedule.id == Intake.schedule_id)
            .join(CabinetItem, CabinetItem.id == Schedule.cabinet_item_id)
            .where(Intake.id == intake_id, CabinetItem.owner_id == owner_id)
        )
        return self._one_or_none(stmt)

    def list_owned(
        self,
        owner_id: uuid.UUID,
        date_from: datetime,
        date_to: datetime,
        status: IntakeStatus | None,
        limit: int,
        offset: int,
    ) -> PageResult[Intake]:
        stmt = (
            select(Intake)
            .join(Schedule, Schedule.id == Intake.schedule_id)
            .join(CabinetItem, CabinetItem.id == Schedule.cabinet_item_id)
            .where(
                CabinetItem.owner_id == owner_id,
                Intake.planned_at >= date_from,
                Intake.planned_at < date_to,
            )
            .order_by(Intake.planned_at, Intake.id)
        )
        if status is not None:
            stmt = stmt.where(Intake.status == status)
        return self._paginate(stmt, limit, offset)


class RecognitionRepository(SQLAlchemyRepository[Recognition]):
    model = Recognition

    def get_owned(self, recognition_id: uuid.UUID, user_id: uuid.UUID) -> Recognition | None:
        stmt = select(Recognition).where(Recognition.id == recognition_id, Recognition.user_id == user_id)
        return self._one_or_none(stmt)

    def list_owned(self, user_id: uuid.UUID, limit: int, offset: int) -> PageResult[Recognition]:
        stmt = (
            select(Recognition)
            .where(Recognition.user_id == user_id)
            .order_by(Recognition.created_at.desc(), Recognition.id)
        )
        return self._paginate(stmt, limit, offset)

    def count_since(self, user_id: uuid.UUID, moment: datetime) -> int:
        stmt = select(func.count()).where(Recognition.user_id == user_id, Recognition.created_at >= moment)
        return self._session.scalar(stmt) or 0

    def lock_with_stale_photos(self, created_before: datetime, limit: int) -> Sequence[Recognition]:
        stmt = (
            select(Recognition)
            .where(Recognition.image_path.is_not(None), Recognition.created_at < created_before)
            .order_by(Recognition.created_at, Recognition.id)
            .limit(limit)
            .with_for_update(of=Recognition, skip_locked=True)
        )
        return self._session.scalars(stmt).unique().all()
