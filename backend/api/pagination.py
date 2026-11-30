"""Shared pagination and date filtering for list endpoints."""

import datetime as dt
import re
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Query
from pydantic import BeforeValidator
from sqlalchemy import ColumnElement, Date, func, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from schemas.api import Page, Pagination

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
MAX_PAGE = 1_000_000_000  # keeps OFFSET within PostgreSQL's bigint


def _iso_only(value: Any) -> Any:
    # Pydantic would otherwise read a plain number as a Unix timestamp.
    if isinstance(value, str) and not ISO_DATE.fullmatch(value):
        raise ValueError("must be a date in the format YYYY-MM-DD")
    return value


DateParam = Annotated[dt.date | None, BeforeValidator(_iso_only), Query()]


@dataclass(frozen=True)
class ListParams:
    page: int
    count: int
    date_from: dt.date | None
    date_until: dt.date | None


def list_params(
    page: Annotated[int, Query(ge=1, le=MAX_PAGE, description="Page number")] = 1,
    count: Annotated[int, Query(ge=1, le=500, description="Records per page")] = 100,
    date_from: DateParam = None,
    date_until: DateParam = None,
) -> ListParams:
    """Both dates are inclusive. Timestamps are compared as UTC days."""
    if date_from and date_until and date_from > date_until:
        raise HTTPException(422, "date_from must not be after date_until")
    return ListParams(page, count, date_from, date_until)


ListQuery = Annotated[ListParams, Depends(list_params)]


def _date_filters(
    column: InstrumentedAttribute, params: ListParams
) -> list[ColumnElement[bool]]:
    start, end = params.date_from, params.date_until
    if isinstance(column.type, Date):
        return [
            *([column >= start] if start else []),
            *([column <= end] if end else []),
        ]
    filters = []
    if start:
        filters.append(column >= _midnight(start))
    if end and end < dt.date.max:  # the last date has no following day
        filters.append(column < _midnight(end + dt.timedelta(days=1)))
    return filters


def _midnight(day: dt.date) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(), tzinfo=dt.UTC)


def paginate[T](
    db: Session,
    model: type,
    params: ListParams,
    *,
    date_column: InstrumentedAttribute,
    order_by: list[Any],
    filters: list[ColumnElement[bool]] | None = None,
) -> Page[T]:
    """Run a filtered, ordered query for one page. `order_by` must be unique."""
    conditions = [*(filters or []), *_date_filters(date_column, params)]
    total = db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0
    rows = db.scalars(
        select(model)
        .where(*conditions)
        .order_by(*order_by)
        .offset((params.page - 1) * params.count)
        .limit(params.count)
    ).all()
    # FastAPI converts the rows to the response schema of the route.
    return Page.model_construct(
        items=list(rows),
        pagination=Pagination(
            page=params.page,
            count=params.count,
            total=total,
            total_pages=-(-total // params.count),
        ),
    )


def valid_range(
    from_date: DateParam = None, to_date: DateParam = None
) -> tuple[dt.date | None, dt.date | None]:
    """Both dates are optional and inclusive. Used by the dashboard."""
    if from_date and to_date and from_date > to_date:
        raise HTTPException(422, "from_date must not be after to_date")
    return from_date, to_date


DateRange = Annotated[tuple, Depends(valid_range)]
