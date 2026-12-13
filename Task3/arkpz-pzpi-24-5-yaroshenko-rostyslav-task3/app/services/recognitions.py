import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.constants import RecognitionRules, Uploads
from app.core.enums import RecognitionStatus
from app.core.exceptions import DomainValidationError, NotFoundError, PayloadTooLargeError
from app.models import Recognition, User
from app.repositories.base import PageResult
from app.repositories.cabinet import RecognitionRepository
from app.repositories.drugs import DrugRepository
from app.services.base import BaseService


def _has_signature(content: bytes, content_type: str) -> bool:
    return all(
        content[offset : offset + len(marker)] == marker
        for offset, marker in Uploads.SIGNATURES[content_type]
    )


class RecognitionService(BaseService):
    def __init__(self, session: Session, settings: Settings) -> None:
        super().__init__(session)
        self._recognitions = RecognitionRepository(session)
        self._drugs = DrugRepository(session)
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

        relative_path = self._store_image(user.id, content, Uploads.EXTENSIONS[content_type])
        try:
            recognition = Recognition(user_id=user.id, image_path=relative_path.as_posix(), barcode=barcode)
            drug = self._drugs.get_by_barcode(barcode) if barcode else None
            if drug is not None:
                recognition.status = RecognitionStatus.DONE
                recognition.matched_drug_id = drug.id
                recognition.confidence = RecognitionRules.EXACT_MATCH_CONFIDENCE
            self._recognitions.add(recognition)
            self._commit()
        except Exception:
            (self._upload_dir / relative_path).unlink(missing_ok=True)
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

    def _store_image(self, user_id: uuid.UUID, content: bytes, extension: str) -> Path:
        directory = self._upload_dir / str(user_id)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{uuid.uuid4()}{extension}"
        path.write_bytes(content)
        return path.relative_to(self._upload_dir)
