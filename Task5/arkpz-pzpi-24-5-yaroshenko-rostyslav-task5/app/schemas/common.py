from typing import Annotated, ClassVar, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.core.constants import Pagination


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UpdateModel(BaseModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def reject_null_for_required_fields(self) -> Self:
        null_fields = sorted(
            name for name in self.model_fields_set - self.nullable_fields if getattr(self, name) is None
        )
        if null_fields:
            raise ValueError(f"Fields must not be null: {', '.join(null_fields)}")
        return self


class Page[ItemT](BaseModel):
    items: list[ItemT]
    total: int
    limit: int
    offset: int


class PageParams(BaseModel):
    limit: int = Field(Pagination.DEFAULT_LIMIT, ge=1, le=Pagination.MAX_LIMIT)
    offset: int = Field(0, ge=0)


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict[str, object]] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class MessageResponse(BaseModel):
    message: str


def _validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Unknown time zone") from exc
    return value


TimeZoneName = Annotated[str, AfterValidator(_validate_timezone)]
