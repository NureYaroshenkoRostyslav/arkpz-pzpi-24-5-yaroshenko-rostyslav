import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.enums import CabinetItemStatus
from app.core.exceptions import ConflictError, NotFoundError
from app.models import CabinetItem, StorageLocation, User
from app.repositories.base import PageResult
from app.repositories.cabinet import (
    CabinetItemRepository,
    ItemPlacementRepository,
    StorageLocationRepository,
)
from app.repositories.drugs import DrugRepository
from app.repositories.users import HealthProfileRepository
from app.schemas.cabinet import CabinetItemCreate, CabinetItemUpdate, LocationCreate, LocationUpdate
from app.services.base import BaseService
from app.services.intake_planning import IntakePlanner


class StorageLocationService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self._locations = StorageLocationRepository(session)

    def list(self, owner: User, limit: int, offset: int) -> PageResult[StorageLocation]:
        return self._locations.list_owned(owner.id, limit, offset)

    def get(self, owner: User, location_id: uuid.UUID) -> StorageLocation:
        location = self._locations.get_owned(location_id, owner.id)
        if location is None:
            raise NotFoundError("storage_location")
        return location

    def create(self, owner: User, data: LocationCreate) -> StorageLocation:
        self._ensure_name_free(owner, data.name)
        location = self._locations.add(StorageLocation(owner_id=owner.id, **data.model_dump()))
        self._commit()
        return location

    def update(self, owner: User, location_id: uuid.UUID, data: LocationUpdate) -> StorageLocation:
        location = self.get(owner, location_id)
        if data.name is not None and data.name != location.name:
            self._ensure_name_free(owner, data.name)
        self._apply_changes(location, data)
        self._commit()
        return self._refresh(location)

    def delete(self, owner: User, location_id: uuid.UUID) -> None:
        self._locations.delete(self.get(owner, location_id))
        self._commit()

    def _ensure_name_free(self, owner: User, name: str) -> None:
        if self._locations.get_by_name(owner.id, name):
            raise ConflictError("location_name_taken")


class CabinetService(BaseService):
    def __init__(self, session: Session, planner: IntakePlanner) -> None:
        super().__init__(session)
        self._planner = planner
        self._placements = ItemPlacementRepository(session)
        self._items = CabinetItemRepository(session)
        self._drugs = DrugRepository(session)
        self._locations = StorageLocationRepository(session)
        self._profiles = HealthProfileRepository(session)

    def search(
        self,
        owner: User,
        status: CabinetItemStatus | None,
        location_id: uuid.UUID | None,
        expires_before: date | None,
        limit: int,
        offset: int,
    ) -> PageResult[CabinetItem]:
        return self._items.search(owner.id, status, location_id, expires_before, limit, offset)

    def get(self, owner: User, item_id: uuid.UUID) -> CabinetItem:
        item = self._items.get_owned(item_id, owner.id)
        if item is None:
            raise NotFoundError("cabinet_item")
        return item

    def create(self, owner: User, data: CabinetItemCreate) -> CabinetItem:
        if self._drugs.get(data.drug_id) is None:
            raise NotFoundError("drug")
        self._ensure_references_owned(owner, data.location_id, data.profile_id)
        item = self._items.add(CabinetItem(owner_id=owner.id, **data.model_dump()))
        self._placements.move(item.id, item.location_id, utc_now())
        self._commit()
        return self._refresh(item)

    def update(self, owner: User, item_id: uuid.UUID, data: CabinetItemUpdate) -> CabinetItem:
        item = self.get(owner, item_id)
        self._ensure_references_owned(
            owner,
            data.location_id if "location_id" in data.model_fields_set else None,
            data.profile_id if "profile_id" in data.model_fields_set else None,
        )
        previous_location_id, previous_expiry = item.location_id, item.expiry_date
        self._apply_changes(item, data)
        self._items.flush()
        if item.location_id != previous_location_id:
            self._placements.move(item.id, item.location_id, utc_now())
        if item.status is not CabinetItemStatus.ACTIVE:
            self._planner.stop_item(item, utc_now())
        elif item.expiry_date != previous_expiry:
            self._planner.replan_item(owner, item)
        self._commit()
        return self._refresh(item)

    def delete(self, owner: User, item_id: uuid.UUID) -> None:
        self._items.delete(self.get(owner, item_id))
        self._commit()

    def _ensure_references_owned(
        self, owner: User, location_id: uuid.UUID | None, profile_id: uuid.UUID | None
    ) -> None:
        if location_id is not None and self._locations.get_owned(location_id, owner.id) is None:
            raise NotFoundError("storage_location")
        if profile_id is not None and self._profiles.get_owned(profile_id, owner.id) is None:
            raise NotFoundError("health_profile")
