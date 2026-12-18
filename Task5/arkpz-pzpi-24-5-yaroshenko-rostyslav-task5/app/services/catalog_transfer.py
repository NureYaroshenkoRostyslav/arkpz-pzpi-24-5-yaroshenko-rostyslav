import csv
import io
import json
from collections.abc import Sequence
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.constants import AuditAction, TransferRules
from app.core.enums import Locale, TransferFormat
from app.core.exceptions import DomainValidationError
from app.models import ActiveSubstance, Drug, Instruction, Manufacturer, User
from app.repositories.drugs import (
    DrugRepository,
    InstructionRepository,
    ManufacturerRepository,
    SubstanceRepository,
)
from app.schemas.admin import CatalogImportResult, CatalogRow, CatalogRowError, CatalogSubstance
from app.schemas.drugs import InstructionCreate
from app.services.audit import AuditService
from app.services.base import BaseService

_RELATION_FIELDS = frozenset({"manufacturer", "manufacturer_country", "substances", "instructions"})
_COLUMN_FIELDS = tuple(name for name in CatalogRow.model_fields if name not in _RELATION_FIELDS)
_CSV_FIELDS = (*_COLUMN_FIELDS, "manufacturer", "manufacturer_country", "substances")


class CatalogTransferService(BaseService):
    def __init__(self, session: Session, audit: AuditService) -> None:
        super().__init__(session)
        self._drugs = DrugRepository(session)
        self._manufacturers = ManufacturerRepository(session)
        self._substances = SubstanceRepository(session)
        self._instructions = InstructionRepository(session)
        self._audit = audit

    def export(self, admin: User, file_format: TransferFormat, ip_address: str | None) -> bytes:
        rows = [self._to_row(drug) for drug in self._drugs.list_all()]
        self._audit.record(
            AuditAction.CATALOG_EXPORT, "drug", None, admin.id, ip_address, {"rows": len(rows)}
        )
        self._commit()
        return _write_csv(rows) if file_format is TransferFormat.CSV else _write_json(rows)

    def import_catalog(
        self,
        admin: User,
        content: bytes,
        file_format: TransferFormat,
        dry_run: bool,
        ip_address: str | None,
    ) -> CatalogImportResult:
        raw_rows = _read_csv(content) if file_format is TransferFormat.CSV else _read_json(content)
        if len(raw_rows) > TransferRules.MAX_ROWS:
            raise DomainValidationError("too_many_rows", limit=TransferRules.MAX_ROWS)
        rows, errors = _validate_rows(raw_rows)
        if errors:
            return CatalogImportResult(applied=False, created=0, updated=0, errors=errors)
        created = sum(self._upsert(row) for row in rows)
        result = CatalogImportResult(
            applied=not dry_run, created=created, updated=len(rows) - created, errors=[]
        )
        if dry_run:
            self._session.rollback()
            return result
        self._audit.record(
            AuditAction.CATALOG_IMPORT,
            "drug",
            None,
            admin.id,
            ip_address,
            {"created": result.created, "updated": result.updated},
        )
        self._commit()
        return result

    def _upsert(self, row: CatalogRow) -> bool:
        manufacturer = (
            self._get_manufacturer(row.manufacturer, row.manufacturer_country) if row.manufacturer else None
        )
        manufacturer_id = manufacturer.id if manufacturer else None
        existing = (
            self._drugs.get_by_barcode(row.barcode)
            if row.barcode
            else self._drugs.find_by_identity(row.trade_name, row.dosage_form, row.strength, manufacturer_id)
        )
        drug = existing or Drug()
        for field in _COLUMN_FIELDS:
            setattr(drug, field, getattr(row, field))
        drug.manufacturer = manufacturer
        drug.substances = [
            self._get_substance(substance)
            for substance in {entry.inn_name.lower(): entry for entry in row.substances}.values()
        ]
        self._drugs.add(drug)
        for instruction in row.instructions:
            self._add_instruction_version(drug, instruction)
        return existing is None

    def _add_instruction_version(self, drug: Drug, data: InstructionCreate) -> None:
        latest = self._instructions.get_latest(drug.id, data.language)
        if latest is not None and InstructionCreate.model_validate(latest, from_attributes=True) == data:
            return
        self._instructions.add(
            Instruction(
                drug_id=drug.id,
                version=self._instructions.next_version(drug.id, data.language),
                **data.model_dump(exclude={"dosage_rules"}),
                dosage_rules=[rule.model_dump(mode="json") for rule in data.dosage_rules],
            )
        )

    def _get_manufacturer(self, name: str, country: str | None) -> Manufacturer:
        manufacturer = self._manufacturers.get_by_name(name) or Manufacturer(name=name)
        manufacturer.country = country or manufacturer.country
        return self._manufacturers.add(manufacturer)

    def _get_substance(self, data: CatalogSubstance) -> ActiveSubstance:
        substance = self._substances.get_by_inn(data.inn_name) or ActiveSubstance(
            inn_name=data.inn_name, name_uk=data.inn_name
        )
        substance.name_uk = data.name_uk or substance.name_uk
        return self._substances.add(substance)

    def _to_row(self, drug: Drug) -> CatalogRow:
        latest = (self._instructions.get_latest(drug.id, language) for language in Locale)
        return CatalogRow(
            **{field: getattr(drug, field) for field in _COLUMN_FIELDS},
            manufacturer=drug.manufacturer.name if drug.manufacturer else None,
            manufacturer_country=drug.manufacturer.country if drug.manufacturer else None,
            substances=[
                CatalogSubstance(inn_name=substance.inn_name, name_uk=substance.name_uk)
                for substance in drug.substances
            ],
            instructions=[
                InstructionCreate.model_validate(instruction, from_attributes=True)
                for instruction in latest
                if instruction is not None
            ],
        )


def _validate_rows(raw_rows: Sequence[Any]) -> tuple[list[CatalogRow], list[CatalogRowError]]:
    rows: list[CatalogRow] = []
    errors: list[CatalogRowError] = []
    barcodes: set[str] = set()
    for number, raw in enumerate(raw_rows, start=1):
        try:
            row = CatalogRow.model_validate(raw)
        except ValidationError as error:
            errors.extend(
                CatalogRowError(
                    row=number, field=".".join(str(part) for part in issue["loc"]), message=issue["msg"]
                )
                for issue in error.errors()
            )
            continue
        if row.barcode in barcodes:
            errors.append(CatalogRowError(row=number, field="barcode", message="Duplicate barcode in file"))
        elif row.barcode is not None:
            barcodes.add(row.barcode)
        rows.append(row)
    return rows, errors


def _write_json(rows: Sequence[CatalogRow]) -> bytes:
    payload = [row.model_dump(mode="json") for row in rows]
    return json.dumps(payload, ensure_ascii=False, indent=2).encode()


def _read_json(content: bytes) -> list[Any]:
    try:
        payload = json.loads(content)
    except ValueError as error:
        raise DomainValidationError("invalid_import_file") from error
    if not isinstance(payload, list):
        raise DomainValidationError("invalid_import_file")
    return payload


def _write_csv(rows: Sequence[CatalogRow]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=_CSV_FIELDS)
    writer.writeheader()
    for row in rows:
        record = row.model_dump(mode="json", exclude={"instructions"})
        substances = (
            f"{substance.inn_name}{TransferRules.PAIR_SEPARATOR}{substance.name_uk or ''}"
            for substance in row.substances
        )
        writer.writerow({**record, "substances": TransferRules.LIST_SEPARATOR.join(substances)})
    return buffer.getvalue().encode(TransferRules.CSV_ENCODING)


def _read_csv(content: bytes) -> list[Any]:
    try:
        reader = csv.DictReader(io.StringIO(content.decode(TransferRules.CSV_ENCODING), newline=""))
        return [_parse_csv_record(record) for record in reader]
    except (UnicodeDecodeError, csv.Error) as error:
        raise DomainValidationError("invalid_import_file") from error


def _parse_csv_record(record: dict[str, Any]) -> dict[str, Any]:
    filled = {str(key): value for key, value in record.items() if value is not None and value != ""}
    substances = filled.get("substances")
    if isinstance(substances, str):
        names = (name.strip() for name in substances.split(TransferRules.LIST_SEPARATOR))
        filled["substances"] = [name for name in names if name]
    return filled
