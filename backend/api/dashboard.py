"""Read-only finance dashboard endpoints.

Activity uses invoice_date, booking_date or the import start (UTC day). Balances are
a position: all invoices issued up to the reporting date, also before from_date. They
include every payment imported so far, also if the reporting date is in the past.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api import dashboard_queries as queries
from api.auth import login_required
from api.dashboard_queries import Period
from api.pagination import DateRange
from database.connection import get_db
from schemas import dashboard as schemas
from schemas.api import ErrorResponse

router = APIRouter(
    prefix="/api/v1/dashboard",
    tags=["dashboard"],
    dependencies=[Depends(login_required)],
    responses={500: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)


def get_period(
    dates: DateRange,
    db: Annotated[Session, Depends(get_db)],
) -> Period:
    """The reporting date is to_date, or the database's current date."""
    from_date, to_date = dates
    return Period(from_date, to_date, to_date or queries.current_date(db))


Db = Annotated[Session, Depends(get_db)]
InPeriod = Annotated[Period, Depends(get_period)]
Limit = Annotated[int, Query(ge=1, le=100, description="Number of partners")]


def _period(period: Period) -> schemas.DashboardPeriod:
    return schemas.DashboardPeriod(
        **period.bounds, reporting_date=period.reporting_date
    )


@router.get("/kpi")
def get_kpis(db: Db, period: InPeriod) -> schemas.KpiSummary:
    """The top-level KPIs in EUR.

    Invoiced totals cover the invoices issued in the period. Outstanding and overdue
    amounts cover all invoices up to the reporting date, also before from_date.
    Payments count whenever they were booked. Overdue means due before to_date, or
    before today without one. Import figures cover all imports.
    """
    metrics = queries.kpi_metrics(db, period)
    return schemas.KpiSummary(period=_period(period), metrics=metrics)


@router.get("/invoices/summary")
def get_invoice_summary(
    db: Db,
    period: InPeriod,
    partner_type: Annotated[schemas.PartnerType | None, Query()] = None,
    transaction_status: Annotated[schemas.TransactionStatus | None, Query()] = None,
    invoice_type: Annotated[schemas.InvoiceType | None, Query()] = None,
) -> schemas.InvoiceSummary:
    """Counts and amounts of the invoices issued in the period."""
    row = queries.invoice_summary(
        db, period, partner_type, transaction_status, invoice_type
    )
    return schemas.InvoiceSummary(period=_period(period), **row)


@router.get("/charts/invoice-trend")
def get_invoice_trend(db: Db, period: InPeriod) -> schemas.InvoiceTrend:
    """Customer invoices, supplier invoices and credit notes per month of invoice_date.

    The total is customer + supplier - credit notes. Empty months are filled with zeros.
    """
    items = queries.invoice_trend(db, period)
    return schemas.InvoiceTrend(period=_period(period), items=items)


@router.get("/charts/invoice-payment-status")
def get_invoice_payment_status(
    db: Db, period: InPeriod
) -> schemas.PaymentStatusDistribution:
    """Unpaid part of the invoices issued in the period, by payment status and partner."""
    items = queries.invoice_payment_status(db, period)
    return schemas.PaymentStatusDistribution(period=_period(period), items=items)


@router.get("/charts/overdue-ageing")
def get_overdue_ageing(db: Db, period: InPeriod) -> schemas.OverdueAgeing:
    """Documents with an unpaid balance at the reporting date; from_date is ignored."""
    items = queries.overdue_ageing(db, period)
    return schemas.OverdueAgeing(reporting_date=period.reporting_date, items=items)


@router.get("/charts/top-customers")
def get_top_customers(
    db: Db, period: InPeriod, limit: Limit = 10
) -> schemas.TopPartners:
    """Customers by sales in the period: invoices minus credit notes."""
    items = queries.top_partners(db, period, "customer", limit)
    return schemas.TopPartners(period=_period(period), items=items)


@router.get("/charts/top-suppliers")
def get_top_suppliers(
    db: Db, period: InPeriod, limit: Limit = 10
) -> schemas.TopPartners:
    """Suppliers by invoices in the period, without credit notes."""
    items = queries.top_partners(db, period, "supplier", limit)
    return schemas.TopPartners(period=_period(period), items=items)


@router.get("/charts/bank-reconciliation")
def get_bank_reconciliation(db: Db, period: InPeriod) -> schemas.BankReconciliation:
    """Bank transactions by matching status, filtered by booking_date.

    Matched requires an equal amount. If an invoice was found but its payments differ
    from its amount, the payment is in manual_review.
    """
    items = queries.bank_reconciliation(db, period)
    return schemas.BankReconciliation(
        period=_period(period),
        items=items,
        missing_fx_rate_count=sum(item["missing_fx_rate_count"] for item in items),
    )


@router.get("/filters")
def get_filters(db: Db, period: InPeriod) -> schemas.DashboardFilters:
    """Values that occur in the invoices of the period."""
    return schemas.DashboardFilters(
        period=_period(period), **queries.filter_metadata(db, period)
    )
