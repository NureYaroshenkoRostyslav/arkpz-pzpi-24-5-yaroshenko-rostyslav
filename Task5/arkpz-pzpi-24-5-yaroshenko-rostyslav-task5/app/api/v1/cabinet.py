import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, UploadFile, status
from pydantic import AwareDatetime

from app.api.deps import (
    CabinetServiceDep,
    CurrentUser,
    LocationServiceDep,
    PageDep,
    RecognitionServiceDep,
    ScheduleServiceDep,
    StorageServiceDep,
)
from app.api.pagination import to_page
from app.core.constants import Validation
from app.core.enums import CabinetItemStatus, IntakeStatus
from app.schemas.cabinet import (
    AdherenceRead,
    CabinetItemCreate,
    CabinetItemRead,
    CabinetItemUpdate,
    IntakeRead,
    IntakeStatusUpdate,
    LocationCreate,
    LocationRead,
    LocationUpdate,
    RecognitionConfirm,
    RecognitionRead,
    ScheduleCreate,
    ScheduleRead,
    ScheduleUpdate,
)
from app.schemas.common import Page
from app.schemas.storage import LocationRiskRead, LocationStateRead

locations_router = APIRouter(prefix="/locations", tags=["storage locations"])
cabinet_router = APIRouter(prefix="/cabinet", tags=["medicine cabinet"])
schedules_router = APIRouter(prefix="/schedules", tags=["schedules"])
intakes_router = APIRouter(prefix="/intakes", tags=["schedules"])
recognitions_router = APIRouter(prefix="/recognitions", tags=["recognitions"])


@locations_router.get("", response_model=Page[LocationRead])
def list_locations(user: CurrentUser, service: LocationServiceDep, page: PageDep) -> object:
    return to_page(service.list(user, page.limit, page.offset), page, LocationRead)


@locations_router.post("", response_model=LocationRead, status_code=status.HTTP_201_CREATED)
def create_location(data: LocationCreate, user: CurrentUser, service: LocationServiceDep) -> object:
    return service.create(user, data)


@locations_router.get("/{location_id}", response_model=LocationRead)
def get_location(location_id: uuid.UUID, user: CurrentUser, service: LocationServiceDep) -> object:
    return service.get(user, location_id)


@locations_router.patch("/{location_id}", response_model=LocationRead)
def update_location(
    location_id: uuid.UUID, data: LocationUpdate, user: CurrentUser, service: LocationServiceDep
) -> object:
    return service.update(user, location_id, data)


@locations_router.delete("/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_location(location_id: uuid.UUID, user: CurrentUser, service: LocationServiceDep) -> None:
    service.delete(user, location_id)


@locations_router.get("/{location_id}/state", response_model=LocationStateRead)
def get_location_state(
    location_id: uuid.UUID, user: CurrentUser, service: StorageServiceDep
) -> LocationStateRead:
    return service.describe_location(user, location_id)


@locations_router.get("/{location_id}/risk", response_model=LocationRiskRead)
def get_location_risk(
    location_id: uuid.UUID, user: CurrentUser, service: StorageServiceDep
) -> LocationRiskRead:
    return service.assess_location(user, location_id)


@cabinet_router.get("", response_model=Page[CabinetItemRead])
def list_cabinet_items(
    user: CurrentUser,
    service: CabinetServiceDep,
    page: PageDep,
    status_filter: Annotated[CabinetItemStatus | None, Query(alias="status")] = None,
    location_id: uuid.UUID | None = None,
    expires_before: date | None = None,
) -> object:
    result = service.search(user, status_filter, location_id, expires_before, page.limit, page.offset)
    return to_page(result, page, CabinetItemRead)


@cabinet_router.post("", response_model=CabinetItemRead, status_code=status.HTTP_201_CREATED)
def create_cabinet_item(data: CabinetItemCreate, user: CurrentUser, service: CabinetServiceDep) -> object:
    return service.create(user, data)


@cabinet_router.get("/{item_id}", response_model=CabinetItemRead)
def get_cabinet_item(item_id: uuid.UUID, user: CurrentUser, service: CabinetServiceDep) -> object:
    return service.get(user, item_id)


@cabinet_router.patch("/{item_id}", response_model=CabinetItemRead)
def update_cabinet_item(
    item_id: uuid.UUID, data: CabinetItemUpdate, user: CurrentUser, service: CabinetServiceDep
) -> object:
    return service.update(user, item_id, data)


@cabinet_router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_cabinet_item(item_id: uuid.UUID, user: CurrentUser, service: CabinetServiceDep) -> None:
    service.delete(user, item_id)


@schedules_router.get("", response_model=Page[ScheduleRead])
def list_schedules(
    user: CurrentUser, service: ScheduleServiceDep, page: PageDep, active_only: bool = False
) -> object:
    return to_page(service.list(user, active_only, page.limit, page.offset), page, ScheduleRead)


@schedules_router.post("", response_model=ScheduleRead, status_code=status.HTTP_201_CREATED)
def create_schedule(data: ScheduleCreate, user: CurrentUser, service: ScheduleServiceDep) -> object:
    return service.create(user, data)


@schedules_router.get("/{schedule_id}", response_model=ScheduleRead)
def get_schedule(schedule_id: uuid.UUID, user: CurrentUser, service: ScheduleServiceDep) -> object:
    return service.get(user, schedule_id)


@schedules_router.patch("/{schedule_id}", response_model=ScheduleRead)
def update_schedule(
    schedule_id: uuid.UUID, data: ScheduleUpdate, user: CurrentUser, service: ScheduleServiceDep
) -> object:
    return service.update(user, schedule_id, data)


@schedules_router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(schedule_id: uuid.UUID, user: CurrentUser, service: ScheduleServiceDep) -> None:
    service.delete(user, schedule_id)


@intakes_router.get("", response_model=Page[IntakeRead])
def list_intakes(
    user: CurrentUser,
    service: ScheduleServiceDep,
    page: PageDep,
    date_from: AwareDatetime | None = None,
    date_to: AwareDatetime | None = None,
    status_filter: Annotated[IntakeStatus | None, Query(alias="status")] = None,
) -> object:
    result = service.list_intakes(user, date_from, date_to, status_filter, page.limit, page.offset)
    return to_page(result, page, IntakeRead)


@intakes_router.get("/adherence", response_model=AdherenceRead)
def get_adherence(
    user: CurrentUser,
    service: ScheduleServiceDep,
    date_from: AwareDatetime | None = None,
    date_to: AwareDatetime | None = None,
    profile_id: uuid.UUID | None = None,
) -> AdherenceRead:
    return service.adherence(user, date_from, date_to, profile_id)


@intakes_router.patch("/{intake_id}", response_model=IntakeRead)
def update_intake_status(
    intake_id: uuid.UUID, data: IntakeStatusUpdate, user: CurrentUser, service: ScheduleServiceDep
) -> object:
    return service.set_intake_status(user, intake_id, data.status)


@recognitions_router.post("", response_model=RecognitionRead, status_code=status.HTTP_201_CREATED)
def create_recognition(
    user: CurrentUser,
    service: RecognitionServiceDep,
    image: Annotated[UploadFile, File()],
    barcode: Annotated[str | None, Form(pattern=Validation.BARCODE_PATTERN)] = None,
) -> object:
    content = image.file.read(service.read_limit_bytes)
    return service.create(user, content, image.content_type, barcode)


@recognitions_router.get("", response_model=Page[RecognitionRead])
def list_recognitions(user: CurrentUser, service: RecognitionServiceDep, page: PageDep) -> object:
    return to_page(service.list(user, page.limit, page.offset), page, RecognitionRead)


@recognitions_router.get("/{recognition_id}", response_model=RecognitionRead)
def get_recognition(recognition_id: uuid.UUID, user: CurrentUser, service: RecognitionServiceDep) -> object:
    return service.get(user, recognition_id)


@recognitions_router.post("/{recognition_id}/confirm", response_model=RecognitionRead)
def confirm_recognition(
    recognition_id: uuid.UUID,
    data: RecognitionConfirm,
    user: CurrentUser,
    service: RecognitionServiceDep,
) -> object:
    return service.confirm(user, recognition_id, data.drug_id)
