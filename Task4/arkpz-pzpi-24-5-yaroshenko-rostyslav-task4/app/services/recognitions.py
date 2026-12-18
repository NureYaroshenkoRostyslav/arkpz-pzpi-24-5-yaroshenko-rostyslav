import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.constants import JobSchedule, RecognitionRules, Uploads
from app.core.enums import RecognitionStatus
from app.core.exceptions import DomainValidationError, NotFoundError, PayloadTooLargeError
from app.domain.matching import DrugReference, MatchScore, classify, rank_drugs
from app.integrations.vision import PackageReader
from app.models import Drug, Recognition, User
from app.repositories.base import PageResult
from app.repositories.cabinet import RecognitionRepository
from app.repositories.drugs import DrugRepository
from app.schemas.settings import RetentionSettings
from app.services.base import BaseService
from app.services.quotas import QuotaService


class RecognitionService(BaseService):
    def __init__(
        self, session: Session, settings: Settings, quotas: QuotaService, reader: PackageReader
    ) -> None:
        super().__init__(session)
        self._recognitions = RecognitionRepository(session)
        self._drugs = DrugRepository(session)
        self._quotas = quotas
        self._reader = reader
        self._upload_dir = settings.upload_dir
        self._max_bytes = settings.max_upload_mb * Uploads.BYTES_IN_MB
        self._max_mb = settings.max_upload_mb

    @property
    def read_limit_bytes(self) -> int:
        return self._max_bytes + 1

    def create(
        self, user: User, content: bytes, content_type: str | None, barcode: str | None
    ) -> Recognition:
        if content_type not in Uploads.ALLOWED_IMAGE_TYPES or not _has_signature(content, content_type):
            raise DomainValidationError("unsupported_file")
        if len(content) > self._max_bytes:
            raise PayloadTooLargeError("file_too_large", limit=self._max_mb)

        self._quotas.ensure_can_recognize(user)
        relative_path = self._store_image(user.id, content, Uploads.EXTENSIONS[content_type])
        try:
            recognition = self._recognitions.add(
                Recognition(user_id=user.id, image_path=relative_path.as_posix(), barcode=barcode)
            )
            self._commit()
        except Exception:
            (self._upload_dir / relative_path).unlink(missing_ok=True)
            raise
        try:
            self._identify(recognition, content)
        except Exception:
            self._discard(recognition, relative_path)
            raise
        return self._refresh(recognition)

    def get(self, user: User, recognition_id: uuid.UUID) -> Recognition:
        recognition = self._recognitions.get_owned(recognition_id, user.id)
        if recognition is None:
            raise NotFoundError("recognition")
        return recognition

    def list(self, user: User, limit: int, offset: int) -> PageResult[Recognition]:
        return self._recognitions.list_owned(user.id, limit, offset)

    def confirm(self, user: User, recognition_id: uuid.UUID, drug_id: uuid.UUID) -> Recognition:
        recognition = self.get(user, recognition_id)
        if self._drugs.get(drug_id) is None:
            raise NotFoundError("drug")
        recognition.matched_drug_id = drug_id
        recognition.is_confirmed = True
        recognition.status = RecognitionStatus.DONE
        self._commit()
        return self._refresh(recognition)

    def _identify(self, recognition: Recognition, content: bytes) -> None:
        drug = self._drugs.get_by_barcode(recognition.barcode) if recognition.barcode else None
        if drug is None:
            package = self._reader.read(content)
            recognition.barcode = package.barcode or recognition.barcode
            recognition.ocr_text = package.text or None
            drug = self._drugs.get_by_barcode(package.barcode) if package.barcode else None
        if drug is not None:
            recognition.status = RecognitionStatus.DONE
            recognition.matched_drug_id = drug.id
            recognition.confidence = RecognitionRules.EXACT_MATCH_CONFIDENCE
        else:
            self._match_text(recognition)
        self._commit()

    def _match_text(self, recognition: Recognition) -> None:
        text = recognition.ocr_text or ""
        drugs = {drug.id: drug for drug in self._drugs.find_similar(text, RecognitionRules.PREFILTER_LIMIT)}
        ranked = rank_drugs([_to_reference(drug) for drug in drugs.values()], text)
        recognition.status = classify(ranked)
        recognition.candidates = [_to_candidate(drugs[score.drug_id], score) for score in ranked]
        if ranked:
            recognition.confidence = _rounded(ranked[0].total)
        if recognition.status is RecognitionStatus.DONE:
            recognition.matched_drug_id = ranked[0].drug_id

    def _discard(self, recognition: Recognition, relative_path: Path) -> None:
        self._session.rollback()
        self._recognitions.delete(recognition)
        self._commit()
        (self._upload_dir / relative_path).unlink(missing_ok=True)

    def _store_image(self, user_id: uuid.UUID, content: bytes, extension: str) -> Path:
        directory = self._upload_dir / str(user_id)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{uuid.uuid4()}{extension}"
        path.write_bytes(content)
        return path.relative_to(self._upload_dir)


class PhotoRetentionService:
    def __init__(self, session: Session, upload_dir: Path, rules: RetentionSettings) -> None:
        self._recognitions = RecognitionRepository(session)
        self._upload_dir = upload_dir
        self._lifetime = timedelta(days=rules.photo_days)

    def purge(self, now: datetime) -> int:
        removed = 0
        while batch := self._recognitions.lock_with_stale_photos(
            now - self._lifetime, JobSchedule.BATCH_SIZE
        ):
            for recognition in batch:
                if recognition.image_path is not None:
                    (self._upload_dir / recognition.image_path).unlink(missing_ok=True)
                recognition.image_path = None
            self._recognitions.flush()
            removed += len(batch)
        return removed


def _has_signature(content: bytes, content_type: str) -> bool:
    return all(
        content[offset : offset + len(marker)] == marker
        for offset, marker in Uploads.SIGNATURES[content_type]
    )


def _to_reference(drug: Drug) -> DrugReference:
    substance_names = [
        name for substance in drug.substances for name in (substance.inn_name, substance.name_uk)
    ]
    return DrugReference(
        drug_id=drug.id,
        names=(drug.trade_name, *substance_names),
        dosage_form=drug.dosage_form,
        strength=drug.strength,
        manufacturer=drug.manufacturer.name if drug.manufacturer else None,
    )


def _to_candidate(drug: Drug, score: MatchScore) -> dict[str, Any]:
    return {
        "drug_id": str(drug.id),
        "trade_name": drug.trade_name,
        "dosage_form": drug.dosage_form,
        "strength": drug.strength,
        "score": float(_rounded(score.total)),
    }


def _rounded(score: float) -> Decimal:
    return Decimal(score).quantize(RecognitionRules.CONFIDENCE_STEP)
