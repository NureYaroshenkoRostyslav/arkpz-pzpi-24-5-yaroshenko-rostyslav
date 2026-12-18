import uuid
from typing import Annotated

from fastapi import APIRouter, Path, Query, status

from app.api.deps import (
    AdminUser,
    ClientIP,
    CurrentUser,
    DrugServiceDep,
    InstructionServiceDep,
    PageDep,
)
from app.api.pagination import to_page
from app.core.constants import FieldLength, Validation
from app.core.enums import InstructionLevel, Locale
from app.core.i18n import get_locale
from app.schemas.common import Page
from app.schemas.drugs import (
    AdaptedInstructionRead,
    DrugCreate,
    DrugRead,
    DrugUpdate,
    InstructionCreate,
    InstructionRead,
    ManufacturerCreate,
    ManufacturerRead,
    SubstanceCreate,
    SubstanceRead,
)

router = APIRouter(prefix="/drugs", tags=["drugs"])
reference_router = APIRouter(tags=["drugs"])


@router.get("", response_model=Page[DrugRead])
def search_drugs(
    _: CurrentUser,
    service: DrugServiceDep,
    page: PageDep,
    q: Annotated[str | None, Query(max_length=FieldLength.TITLE)] = None,
) -> object:
    return to_page(service.search(q, page.limit, page.offset), page, DrugRead)


@router.get("/barcode/{barcode}", response_model=DrugRead)
def get_drug_by_barcode(
    barcode: Annotated[str, Path(pattern=Validation.BARCODE_PATTERN)],
    _: CurrentUser,
    service: DrugServiceDep,
) -> object:
    return service.get_by_barcode(barcode)


@router.get("/{drug_id}", response_model=DrugRead)
def get_drug(drug_id: uuid.UUID, _: CurrentUser, service: DrugServiceDep) -> object:
    return service.get(drug_id)


@router.post("", response_model=DrugRead, status_code=status.HTTP_201_CREATED)
def create_drug(data: DrugCreate, admin: AdminUser, service: DrugServiceDep, ip: ClientIP) -> object:
    return service.create(admin, data, ip)


@router.patch("/{drug_id}", response_model=DrugRead)
def update_drug(
    drug_id: uuid.UUID, data: DrugUpdate, admin: AdminUser, service: DrugServiceDep, ip: ClientIP
) -> object:
    return service.update(admin, drug_id, data, ip)


@router.delete("/{drug_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_drug(drug_id: uuid.UUID, admin: AdminUser, service: DrugServiceDep, ip: ClientIP) -> None:
    service.delete(admin, drug_id, ip)


@router.get("/{drug_id}/instruction", response_model=InstructionRead)
def get_instruction(
    drug_id: uuid.UUID,
    _: CurrentUser,
    service: DrugServiceDep,
    language: Locale | None = None,
) -> object:
    return service.get_instruction(drug_id, language or get_locale())


@router.get("/{drug_id}/instruction/adapted", response_model=AdaptedInstructionRead)
def get_adapted_instruction(
    drug_id: uuid.UUID,
    user: CurrentUser,
    service: InstructionServiceDep,
    level: InstructionLevel = InstructionLevel.SHORT,
    language: Locale | None = None,
    profile_id: uuid.UUID | None = None,
) -> AdaptedInstructionRead:
    return service.get_adapted(user, drug_id, language or get_locale(), level, profile_id)


@router.post("/{drug_id}/instructions", response_model=InstructionRead, status_code=status.HTTP_201_CREATED)
def add_instruction(
    drug_id: uuid.UUID,
    data: InstructionCreate,
    admin: AdminUser,
    service: DrugServiceDep,
    ip: ClientIP,
) -> object:
    return service.add_instruction(admin, drug_id, data, ip)


@reference_router.get("/manufacturers", response_model=list[ManufacturerRead])
def list_manufacturers(_: CurrentUser, service: DrugServiceDep) -> object:
    return service.list_manufacturers()


@reference_router.post("/manufacturers", response_model=ManufacturerRead, status_code=status.HTTP_201_CREATED)
def create_manufacturer(data: ManufacturerCreate, _: AdminUser, service: DrugServiceDep) -> object:
    return service.create_manufacturer(data)


@reference_router.get("/substances", response_model=list[SubstanceRead])
def list_substances(_: CurrentUser, service: DrugServiceDep) -> object:
    return service.list_substances()


@reference_router.post("/substances", response_model=SubstanceRead, status_code=status.HTTP_201_CREATED)
def create_substance(data: SubstanceCreate, _: AdminUser, service: DrugServiceDep) -> object:
    return service.create_substance(data)
