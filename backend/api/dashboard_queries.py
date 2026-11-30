"""SQL for the dashboard. Everything is aggregated by PostgreSQL in NUMERIC."""

import datetime as dt
from dataclasses import dataclass
from typing import Any, get_args

from sqlalchemy import ColumnElement, RowMapping, and_, case, func, select, text
from sqlalchemy.orm import Session

from models.views import InvoiceFinancials as F
from queries import kpi_queries
from schemas.dashboard import MatchingStatus, OpenStatus

# The same sides as in queries/kpi_queries.py. Credit notes are payable.
RECEIVABLE = F.direction == "receivable"
PAYABLE = F.direction == "payable"

MAX_FILLED_MONTHS = 240  # longer ranges are not padded with empty months


@dataclass(frozen=True)
class Period:
    from_date: dt.date | None
    to_date: dt.date | None
    reporting_date: dt.date

    def contains(self, column: Any) -> ColumnElement[bool]:
        conditions = []
        if self.from_date:
            conditions.append(column >= self.from_date)
        if self.to_date:
            conditions.append(column <= self.to_date)
        return and_(True, *conditions)

    @property
    def bounds(self) -> dict[str, dt.date | None]:
        return {"from_date": self.from_date, "to_date": self.to_date}


def _count(*where: Any) -> ColumnElement[int]:
    return func.count().filter(and_(True, *where))


def _total(column: Any, *where: Any) -> ColumnElement[Any]:
    """0 without records, NULL if no record has a value, else the known total."""
    condition = and_(True, *where)
    return case(
        (func.count().filter(condition) == 0, 0),
        else_=func.round(func.sum(column).filter(condition), 2),
    )


def _one(db: Session, statement: Any, params: dict | None = None) -> RowMapping:
    return db.execute(statement, params or {}).mappings().one()


def _all(db: Session, statement: Any, params: dict | None = None) -> list[RowMapping]:
    return list(db.execute(statement, params or {}).mappings())


def _overdue(period: Period) -> ColumnElement[bool]:
    return and_(F.is_open, F.due_date < period.reporting_date)


# Matched requires an equal amount: the payments of every invoice this payment belongs to
# add up to that invoice. An invoice was found but differs: manual_review, also if the
# match was confirmed. Marked 'matched' without a usable invoice: unmatched.
BANK_RECONCILIATION = text(
    """
WITH assigned AS (
    SELECT a.transaction_id, BOOL_AND(f.transaction_status = 'completed') AS is_equal
    FROM vw_invoice_payment_allocations a
    JOIN vw_invoice_financials f ON f.invoice_number = a.invoice_no
    GROUP BY a.transaction_id
),
converted AS (
    SELECT
        CASE
            WHEN a.is_equal THEN 'matched'
            WHEN a.transaction_id IS NOT NULL THEN 'manual_review'
            WHEN t.reconciliation_status = 'matched' THEN 'unmatched'
            ELSE t.reconciliation_status
        END AS status,
        ROUND(ABS(t.amount) / CASE WHEN t.currency = 'EUR' THEN 1::NUMERIC ELSE r.rate END, 2)
            AS amount_eur
    FROM bank_transactions t
    LEFT JOIN assigned a ON a.transaction_id = t.id
    LEFT JOIN LATERAL (
        SELECT f.rate FROM fx_rates f
        WHERE t.currency <> 'EUR' AND f.currency = t.currency AND f.rate_date <= t.booking_date
        ORDER BY f.rate_date DESC
        LIMIT 1
    ) r ON TRUE
    WHERE (CAST(:from_date AS DATE) IS NULL OR t.booking_date >= CAST(:from_date AS DATE))
      AND (CAST(:to_date AS DATE) IS NULL OR t.booking_date <= CAST(:to_date AS DATE))
)
SELECT
    status,
    COUNT(*) AS transaction_count,
    SUM(amount_eur) AS total_amount_eur,
    COUNT(*) FILTER (WHERE amount_eur IS NULL) AS missing_fx_rate_count
FROM converted
GROUP BY status
"""
)

def current_date(db: Session) -> dt.date:
    return db.scalar(select(func.current_date()))


def kpi_metrics(db: Session, period: Period) -> dict[str, Any]:
    """Executes queries/kpi_queries.py; uses no view."""
    return {
        **_one(db, kpi_queries.INVOICE_KPIS, period.bounds),
        **_one(db, kpi_queries.BALANCE_KPIS, {"reference_date": period.reporting_date}),
        **_one(db, kpi_queries.IMPORT_KPIS),
        "unmatched_transactions": kpi_queries.UNMATCHED_TRANSACTIONS_PLACEHOLDER,
    }


def invoice_summary(
    db: Session,
    period: Period,
    partner_type: str | None,
    transaction_status: str | None,
    invoice_type: str | None,
) -> RowMapping:
    filters = [period.contains(F.invoice_date)]
    if partner_type:
        filters.append(
            F.is_customer_invoice if partner_type == "customer" else F.is_supplier_invoice
        )
    if transaction_status:
        filters.append(F.transaction_status == transaction_status)
    if invoice_type:
        filters.append(F.invoice_type == invoice_type)
    gross = F.gross_amount_eur_signed
    return _one(
        db,
        select(
            _count().label("total_invoice_count"),
            _total(gross).label("total_gross_amount_eur"),
            _total(gross, F.is_customer_invoice).label("customer_invoice_amount_eur"),
            _total(gross, F.is_supplier_invoice).label("supplier_invoice_amount_eur"),
            _total(gross, F.is_credit_note).label("credit_note_amount_eur"),
            _count(F.transaction_status == "completed").label("fully_paid_count"),
            _count(F.transaction_status == "partially_completed").label("partially_paid_count"),
            _count(F.transaction_status == "pending").label("pending_count"),
            _count(_overdue(period)).label("overdue_count"),
            _total(F.pending_amount_eur_signed).label("total_pending_amount_eur"),
            _total(F.paid_amount_eur).label("total_paid_amount_eur"),
            _count(F.is_missing_fx_rate).label("missing_fx_rate_count"),
        ).where(*filters),
    )


def _months(period: Period, found: list[str]) -> list[str]:
    def index(month: str) -> int:
        return int(month[:4]) * 12 + int(month[5:7]) - 1

    start = period.from_date.isoformat()[:7] if period.from_date else min(found, default=None)
    end = period.to_date.isoformat()[:7] if period.to_date else max(found, default=None)
    if start is None or end is None or index(end) - index(start) >= MAX_FILLED_MONTHS:
        return sorted(found)
    return [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in range(index(start), index(end) + 1)]


def invoice_trend(db: Session, period: Period) -> list[dict[str, Any]]:
    month = func.to_char(F.invoice_date, "YYYY-MM")
    gross = F.gross_amount_eur
    rows = _all(
        db,
        select(
            month.label("period"),
            _total(gross, F.is_customer_invoice, ~F.is_credit_note).label("customer_invoice_amount"),
            _total(gross, F.is_supplier_invoice, ~F.is_credit_note).label("supplier_invoice_amount"),
            _total(gross, F.is_credit_note).label("credit_notes"),
            # customer + supplier - credit notes, like total_invoiced_eur
            _total(F.gross_amount_eur_signed).label("total_invoice_amount"),
            _count().label("invoice_count"),
            _count(F.is_missing_fx_rate).label("missing_fx_rate_count"),
        )
        .where(period.contains(F.invoice_date))
        .group_by(text("1")),
    )
    by_month = {row["period"]: dict(row) for row in rows}
    empty = {
        "customer_invoice_amount": 0,
        "supplier_invoice_amount": 0,
        "credit_notes": 0,
        "total_invoice_amount": 0,
        "invoice_count": 0,
        "missing_fx_rate_count": 0,
    }
    return [
        by_month.get(name, {"period": name, **empty})
        for name in _months(period, list(by_month))
    ]


def invoice_payment_status(db: Session, period: Period) -> list[RowMapping]:
    order = case({name: n for n, name in enumerate(get_args(OpenStatus))}, value=F.transaction_status)
    amount = _total(F.pending_amount_eur_signed).label("amount_eur")  # unpaid part
    return _all(
        db,
        select(
            F.transaction_status.label("status"),
            F.partner_number,
            F.partner_name,
            _count().label("invoice_count"),
            amount,
            _count(F.is_missing_fx_rate).label("missing_fx_rate_count"),
        )
        .where(
            period.contains(F.invoice_date),
            F.transaction_status.in_(get_args(OpenStatus)),
        )
        .group_by(F.transaction_status, F.partner_number, F.partner_name)
        .order_by(order, amount.desc().nulls_last(), F.partner_number.nulls_last()),
    )


def overdue_ageing(db: Session, period: Period) -> list[RowMapping]:
    """One row per document with an unpaid balance, the oldest due date first."""
    days = period.reporting_date - F.due_date
    age = case(
        (days > 90, "More than 90 days"),
        (days > 60, "61-90 days"),
        (days > 30, "31-60 days"),
        (days > 0, "1-30 days"),
        else_="Not overdue",
    )
    return _all(
        db,
        select(
            age.label("age"),
            case((days > 0, days), else_=0).label("days_overdue"),
            F.due_date,
            F.invoice_number.label("invoice_no"),
            F.partner_number,
            F.partner_name,
            case((RECEIVABLE, F.balance_eur), else_=0).label("receivables_eur"),
            case((PAYABLE, F.balance_eur), else_=0).label("payables_eur"),
        )
        .where(F.is_outstanding, F.invoice_date <= period.reporting_date)
        .order_by(F.due_date.nulls_last(), F.invoice_number),
    )


def top_partners(
    db: Session, period: Period, partner_type: str, limit: int
) -> list[RowMapping]:
    """Customer sales are invoices minus credit notes; suppliers are invoices only."""
    if partner_type == "customer":
        documents = [F.is_customer_invoice]
    else:
        documents = [F.is_supplier_invoice, ~F.is_credit_note]
    total = _total(F.gross_amount_eur_signed).label("total_invoiced_eur")
    return _all(
        db,
        select(
            F.partner_number,
            F.partner_name,
            _count().label("invoice_count"),
            total,
            _total(F.paid_amount_eur).label("paid_amount_eur"),
            _total(F.pending_amount_eur_signed).label("outstanding_amount_eur"),
            _count(F.is_missing_fx_rate).label("missing_fx_rate_count"),
        )
        .where(*documents, F.partner_type == partner_type, period.contains(F.invoice_date))
        .group_by(F.partner_number, F.partner_name)
        .order_by(total.desc().nulls_last(), F.partner_number)
        .limit(limit),
    )


def bank_reconciliation(db: Session, period: Period) -> list[dict[str, Any]]:
    rows = _all(db, BANK_RECONCILIATION, period.bounds)
    empty = {"transaction_count": 0, "total_amount_eur": 0, "missing_fx_rate_count": 0}
    return _fill("status", get_args(MatchingStatus), rows, empty)


def filter_metadata(db: Session, period: Period) -> dict[str, Any]:
    def distinct(column: Any) -> ColumnElement[Any]:
        return func.array_agg(column.distinct()).filter(column.is_not(None))

    row = _one(
        db,
        select(
            distinct(F.invoice_type).label("invoice_types"),
            distinct(F.transaction_status).label("transaction_statuses"),
            distinct(F.partner_type).label("partner_types"),
            distinct(F.currency).label("currencies"),
            func.min(F.invoice_date).label("earliest_invoice_date"),
            func.max(F.invoice_date).label("latest_invoice_date"),
        ).where(period.contains(F.invoice_date)),
    )
    return {
        name: value if name.endswith("_date") else sorted(value or [])
        for name, value in row.items()
    }


def _fill(
    key: str, names: tuple[str, ...], rows: list[RowMapping], empty: dict[str, Any]
) -> list[dict[str, Any]]:
    """Every category in fixed order, with zeros where nothing was found."""
    found = {row[key]: dict(row) for row in rows}
    return [found.get(name, {key: name, **empty}) for name in names]
