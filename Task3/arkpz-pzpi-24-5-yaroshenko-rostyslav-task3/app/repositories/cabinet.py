import uuid
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.core.constants import IntakeRules
from app.core.enums import CabinetItemStatus, IntakeStatus
from app.models import CabinetItem, Intake, Recognition, Schedule, StorageLocation
from app.repositories.base import OwnedRepository, PageResult, SQLAlchemyRepository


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
