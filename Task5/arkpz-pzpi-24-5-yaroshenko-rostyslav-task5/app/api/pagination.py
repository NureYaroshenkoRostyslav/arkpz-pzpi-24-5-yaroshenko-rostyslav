from typing import Any

from pydantic import BaseModel

from app.repositories.base import PageResult
from app.schemas.common import Page, PageParams


def to_page[SchemaT: BaseModel](
    result: PageResult[Any], params: PageParams, schema: type[SchemaT]
) -> Page[SchemaT]:
    return Page[SchemaT](
        items=[schema.model_validate(item) for item in result.items],
        total=result.total,
        limit=params.limit,
        offset=params.offset,
    )
