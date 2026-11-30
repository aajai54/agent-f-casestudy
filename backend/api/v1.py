"""Read-only endpoints under /api/v1."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from api.auth import login_required
from api.pagination import ListQuery, paginate
from database.connection import get_db
from schemas.api import (
    BankTransactionResponse,
    ChartOfAccountResponse,
    ErrorResponse,
    FxRateResponse,
    ImportErrorResponse,
    ImportHistoryResponse,
    InvoiceResponse,
    Page,
    PartnerResponse,
    UserResponse,
)

router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(login_required)],
    responses={500: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)

Db = Annotated[Session, Depends(get_db)]


@router.get("/users/me", tags=["users"], responses={404: {"model": ErrorResponse}})
def get_current_user(db: Db) -> UserResponse:
    """Return the first user until authentication exists."""
    user = db.scalars(
        select(models.User).order_by(models.User.created_at, models.User.id).limit(1)
    ).first()
    if user is None:
        raise HTTPException(404, "User not found")
    return UserResponse(email=user.email)


@router.get("/import-history", tags=["imports"])
def list_import_history(db: Db, params: ListQuery) -> Page[ImportHistoryResponse]:
    """Newest first. Dates filter on started_at."""
    model = models.ImportHistory
    return paginate(
        db,
        model,
        params,
        date_column=model.started_at,
        order_by=[model.started_at.desc(), model.id],
    )


@router.get("/import-errors", tags=["imports"])
def list_import_errors(
    db: Db,
    params: ListQuery,
    import_run_id: Annotated[
        UUID | None, Query(description="Only errors of this import history record")
    ] = None,
) -> Page[ImportErrorResponse]:
    """Includes warnings, whose error_code starts with WARNING_. Dates filter on created_at."""
    model = models.ImportError_
    return paginate(
        db,
        model,
        params,
        date_column=model.created_at,
        order_by=[model.id],
        filters=[model.batch_id == import_run_id] if import_run_id else None,
    )


@router.get("/invoices", tags=["accounting"])
def list_invoices(db: Db, params: ListQuery) -> Page[InvoiceResponse]:
    """Dates filter on invoice_date."""
    model = models.Invoice
    return paginate(
        db, model, params, date_column=model.invoice_date, order_by=[model.invoice_no]
    )


@router.get("/partners", tags=["accounting"])
def list_partners(db: Db, params: ListQuery) -> Page[PartnerResponse]:
    """Dates filter on created_date; partners without one match only unfiltered."""
    model = models.Partner
    return paginate(
        db, model, params, date_column=model.created_date, order_by=[model.partner_no]
    )


@router.get("/fx-rates", tags=["accounting"])
def list_fx_rates(db: Db, params: ListQuery) -> Page[FxRateResponse]:
    """USD per 1 EUR. Dates filter on rate_date."""
    model = models.FxRate
    return paginate(
        db, model, params, date_column=model.rate_date, order_by=[model.id]
    )


@router.get("/chart-of-accounts", tags=["accounting"])
def list_chart_of_accounts(db: Db, params: ListQuery) -> Page[ChartOfAccountResponse]:
    """Dates filter on created_at, the time of import."""
    model = models.ChartOfAccount
    return paginate(
        db, model, params, date_column=model.created_at, order_by=[model.account_code]
    )


@router.get("/bank-transactions", tags=["accounting"])
def list_bank_transactions(db: Db, params: ListQuery) -> Page[BankTransactionResponse]:
    """Dates filter on booking_date."""
    model = models.BankTransaction
    return paginate(
        db, model, params, date_column=model.booking_date, order_by=[model.id]
    )
