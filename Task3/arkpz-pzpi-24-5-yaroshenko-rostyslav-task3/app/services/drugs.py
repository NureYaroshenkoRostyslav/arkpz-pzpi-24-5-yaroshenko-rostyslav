import uuid
from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core.constants import AuditAction
from app.core.enums import Locale
from app.core.exceptions import ConflictError, DomainValidationError, NotFoundError
from app.models import ActiveSubstance, Drug, Instruction, Manufacturer, User
from app.repositories.base import PageResult
from app.repositories.drugs import (
    DrugRepository,
    InstructionRepository,
    ManufacturerRepository,
    SubstanceRepository,
)
from app.schemas.drugs import DrugCreate, DrugUpdate, InstructionCreate, ManufacturerCreate, SubstanceCreate
from app.services.audit import AuditService
from app.services.base import BaseService


class DrugService(BaseService):
    def __init__(self, session: Session, audit: AuditService) -> None:
        super().__init__(session)
        self._drugs = DrugRepository(session)
        self._manufacturers = ManufacturerRepository(session)
        self._substances = SubstanceRepository(session)
        self._instructions = InstructionRepository(session)
        self._audit = audit

    def search(self, query: str | None, limit: int, offset: int) -> PageResult[Drug]:
        return self._drugs.search(query.strip() if query else None, limit, offset)

    def get(self, drug_id: uuid.UUID) -> Drug:
        drug = self._drugs.get(drug_id)
        if drug is None:
            raise NotFoundError("drug")
        return drug

    def get_by_barcode(self, barcode: str) -> Drug:
        drug = self._drugs.get_by_barcode(barcode)
        if drug is None:
            raise NotFoundError("drug")
        return drug

    def create(self, admin: User, data: DrugCreate, ip_address: str | None) -> Drug:
        self._ensure_barcode_free(data.barcode)
        self._ensure_manufacturer_exists(data.manufacturer_id)
        drug = Drug(**data.model_dump(exclude={"substance_ids"}))
        drug.substances = list(self._load_substances(data.substance_ids))
        self._drugs.add(drug)
        self._audit.record(AuditAction.DRUG_CREATE, "drug", drug.id, admin.id, ip_address)
        self._commit()
        return drug

    def update(self, admin: User, drug_id: uuid.UUID, data: DrugUpdate, ip_address: str | None) -> Drug:
        drug = self.get(drug_id)
        if data.barcode is not None and data.barcode != drug.barcode:
            self._ensure_barcode_free(data.barcode)
        if "manufacturer_id" in data.model_fields_set:
            self._ensure_manufacturer_exists(data.manufacturer_id)
        self._apply_changes(drug, data, exclude={"substance_ids"})
        if data.substance_ids is not None:
            drug.substances = list(self._load_substances(data.substance_ids))
        self._ensure_valid_storage_range(drug)
        self._audit.record(
            AuditAction.DRUG_UPDATE,
            "drug",
            drug.id,
            admin.id,
            ip_address,
            data.model_dump(exclude_unset=True, mode="json"),
        )
        self._commit()
        return self._refresh(drug)

    def delete(self, admin: User, drug_id: uuid.UUID, ip_address: str | None) -> None:
        drug = self.get(drug_id)
        if self._drugs.is_used_in_cabinets(drug.id):
            raise ConflictError("drug_in_use")
        self._audit.record(
            AuditAction.DRUG_DELETE,
            "drug",
            drug.id,
            admin.id,
            ip_address,
            {"trade_name": drug.trade_name},
        )
        self._drugs.delete(drug)
        self._commit()

    def list_manufacturers(self) -> Sequence[Manufacturer]:
        return self._manufacturers.list_all()

    def create_manufacturer(self, data: ManufacturerCreate) -> Manufacturer:
        if self._manufacturers.get_by_name(data.name):
            raise ConflictError("manufacturer_taken")
        manufacturer = self._manufacturers.add(Manufacturer(**data.model_dump()))
        self._commit()
        return manufacturer

    def list_substances(self) -> Sequence[ActiveSubstance]:
        return self._substances.list_all()

    def create_substance(self, data: SubstanceCreate) -> ActiveSubstance:
        if self._substances.get_by_inn(data.inn_name):
            raise ConflictError("substance_taken")
        substance = self._substances.add(ActiveSubstance(**data.model_dump()))
        self._commit()
        return substance

    def get_instruction(self, drug_id: uuid.UUID, language: Locale) -> Instruction:
        self.get(drug_id)
        instruction = self._instructions.get_latest(drug_id, language)
        if instruction is None:
            raise NotFoundError("instruction")
        return instruction

    def add_instruction(
        self, admin: User, drug_id: uuid.UUID, data: InstructionCreate, ip_address: str | None
    ) -> Instruction:
        self.get(drug_id)
        instruction = self._instructions.add(
            Instruction(
                drug_id=drug_id,
                version=self._instructions.next_version(drug_id, data.language),
                **data.model_dump(exclude={"dosage_rules"}),
                dosage_rules=[rule.model_dump(mode="json") for rule in data.dosage_rules],
            )
        )
        self._audit.record(
            AuditAction.INSTRUCTION_CREATE,
            "instruction",
            instruction.id,
            admin.id,
            ip_address,
            {"drug_id": str(drug_id), "version": instruction.version},
        )
        self._commit()
        return instruction

    def _ensure_barcode_free(self, barcode: str | None) -> None:
        if barcode and self._drugs.get_by_barcode(barcode):
            raise ConflictError("barcode_taken")

    def _ensure_manufacturer_exists(self, manufacturer_id: uuid.UUID | None) -> None:
        if manufacturer_id is not None and self._manufacturers.get(manufacturer_id) is None:
            raise NotFoundError("manufacturer")

    def _load_substances(self, ids: Sequence[uuid.UUID]) -> Sequence[ActiveSubstance]:
        substances = self._substances.get_many(ids)
        if len(substances) != len(set(ids)):
            raise NotFoundError("active_substance")
        return substances

    @staticmethod
    def _ensure_valid_storage_range(drug: Drug) -> None:
        low, high = drug.storage_temp_min, drug.storage_temp_max
        if low is not None and high is not None and low > high:
            raise DomainValidationError("invalid_temperature_range")
