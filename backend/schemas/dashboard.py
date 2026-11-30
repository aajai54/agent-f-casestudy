"""Dashboard response schemas.

EUR totals leave out records without an exchange rate, and every response counts
those records. A total is null if none of its records has a rate, and 0.00 only if
there are no records or they really add up to zero. Amounts are decimal strings.
"""

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, PlainSerializer

Money = Annotated[Decimal, AfterValidator(lambda value: value.quantize(Decimal("0.01")))]
UtcTimestamp = Annotated[
    dt.datetime, AfterValidator(lambda value: value.astimezone(dt.UTC))
]
# Calculated as Decimal; becomes a JSON number only when the response is written.
JsonMoney = Annotated[
    Money, PlainSerializer(float, return_type=float, when_used="json")
]

TransactionStatus = Literal[
    "completed", "partially_completed", "pending", "overpaid", "requires_review"
]
# The statuses of invoice-payment-status.
OpenStatus = Literal["pending", "partially_completed", "overpaid"]
MatchingStatus = Literal["matched", "suggested", "unmatched", "manual_review"]
PartnerType = Literal["customer", "supplier"]
InvoiceType = Literal["Rechnung", "Gutschrift"]
AgeBucket = Literal[
    "Not overdue", "1-30 days", "31-60 days", "61-90 days", "More than 90 days"
]


class DashboardPeriod(BaseModel):
    from_date: dt.date | None
    to_date: dt.date | None
    reporting_date: dt.date


class DashboardResponse(BaseModel):
    period: DashboardPeriod
    currency: Literal["EUR"] = "EUR"


class KpiMetrics(BaseModel):
    """Amounts are JSON numbers, and null if a needed exchange rate is missing."""

    total_invoices: int
    total_invoiced_eur: JsonMoney | None
    total_receivables: JsonMoney | None
    outstanding_receivables_eur: JsonMoney | None
    outstanding_payables_eur: JsonMoney | None
    overdue_receivables_eur: JsonMoney | None
    overdue_payables_eur: JsonMoney | None
    unmatched_transactions: int = Field(description="TODO: placeholder, always 0")
    import_errors: int
    last_imported_at: UtcTimestamp | None
    latest_record_at: UtcTimestamp | None = Field(
        description="Latest invoice_date in the range, at midnight UTC"
    )


class KpiSummary(DashboardResponse):
    metrics: KpiMetrics


class InvoiceSummary(DashboardResponse):
    total_invoice_count: int
    total_gross_amount_eur: Money | None
    customer_invoice_amount_eur: Money | None
    supplier_invoice_amount_eur: Money | None
    credit_note_amount_eur: Money | None
    fully_paid_count: int
    partially_paid_count: int
    pending_count: int
    overdue_count: int
    total_pending_amount_eur: Money | None
    total_paid_amount_eur: Money | None
    missing_fx_rate_count: int


class InvoiceTrendItem(BaseModel):
    period: str = Field(description="YYYY-MM")
    customer_invoice_amount: Money | None = Field(description="Without credit notes")
    supplier_invoice_amount: Money | None = Field(description="Without credit notes")
    credit_notes: Money | None = Field(description="As a positive amount")
    total_invoice_amount: Money | None = Field(
        description="Customer + supplier invoices - credit notes, like total_invoiced_eur"
    )
    invoice_count: int
    missing_fx_rate_count: int


class InvoiceTrend(DashboardResponse):
    items: list[InvoiceTrendItem]


class OverdueAgeingItem(BaseModel):
    """One document with an unpaid balance, on exactly one side. Credit notes are payable."""

    age: AgeBucket
    days_overdue: int
    due_date: dt.date | None
    invoice_no: str
    partner_number: str | None
    partner_name: str | None
    receivables_eur: Money | None = Field(description="Null if a rate is missing")
    payables_eur: Money | None = Field(description="Null if a rate is missing")


class OverdueAgeing(BaseModel):
    reporting_date: dt.date
    currency: Literal["EUR"] = "EUR"
    items: list[OverdueAgeingItem]


class PaymentStatusItem(BaseModel):
    status: OpenStatus
    partner_number: str | None
    partner_name: str | None
    invoice_count: int
    amount_eur: Money | None = Field(
        description="Unpaid part. Negative: overpaid, or open credit notes"
    )
    missing_fx_rate_count: int


class PaymentStatusDistribution(DashboardResponse):
    items: list[PaymentStatusItem]


class TopPartnerItem(BaseModel):
    """All amounts belong to the invoices issued in the period."""

    partner_number: str
    partner_name: str
    invoice_count: int
    total_invoiced_eur: Money | None
    paid_amount_eur: Money | None = Field(
        description="Converted at each payment's date, so it can contain FX differences"
    )
    outstanding_amount_eur: Money | None
    missing_fx_rate_count: int


class TopPartners(DashboardResponse):
    items: list[TopPartnerItem]


class BankReconciliationItem(BaseModel):
    """Matched means that the invoice is paid with exactly its amount."""

    status: MatchingStatus
    transaction_count: int
    total_amount_eur: Money | None = Field(
        description="Money in and money out added up without signs"
    )
    missing_fx_rate_count: int


class BankReconciliation(DashboardResponse):
    items: list[BankReconciliationItem]
    missing_fx_rate_count: int


class DashboardFilters(BaseModel):
    period: DashboardPeriod
    invoice_types: list[str]
    transaction_statuses: list[str]
    partner_types: list[str]
    currencies: list[str]
    earliest_invoice_date: dt.date | None
    latest_invoice_date: dt.date | None
