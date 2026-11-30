"""API response schemas. Monetary values are serialized as exact decimal strings."""

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict


def mask_iban(value: str | None) -> str | None:
    """Keep the country and check digits and the last four characters."""
    if value is None:
        return None
    compact = "".join(value.split())
    if len(compact) < 12:  # too short to show any part of it
        return "****"
    return f"{compact[:4]}****{compact[-4:]}"


MaskedIban = Annotated[str | None, AfterValidator(mask_iban)]


class ErrorResponse(BaseModel):
    detail: str


class Pagination(BaseModel):
    page: int
    count: int
    total: int
    total_pages: int


class Page[T](BaseModel):
    items: list[T]
    pagination: Pagination


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LineageRecord(Record):
    batch_id: UUID | None
    source_file: str
    source_row: int
    created_at: dt.datetime
    updated_at: dt.datetime


class UserResponse(Record):
    email: str
    # Fixed default: the users table has no name column yet.
    name: str = "Admin"


class ImportHistoryResponse(Record):
    id: UUID
    batch_name: str
    source_file: str
    file_hash: str
    source_format: str
    status: str
    records_read: int
    records_loaded: int
    records_inserted: int
    records_updated: int
    records_skipped: int
    records_rejected: int
    records_flagged: int
    summary: str | None
    started_at: dt.datetime
    completed_at: dt.datetime | None


class ImportErrorResponse(Record):
    """Without the raw source record, which may contain any customer data."""

    id: int
    batch_id: UUID
    source_file: str
    source_row: int | None
    business_key: str | None
    error_code: str
    error_message: str
    created_at: dt.datetime


class InvoiceResponse(Record):
    """Without batch_id and source_row."""

    invoice_no: str
    partner_no: str | None
    invoice_date: dt.date
    due_date: dt.date | None
    currency: str
    direction: Literal["receivable", "payable"]
    net_amount: Decimal
    vat_rate_pct: Decimal
    vat_amount: Decimal
    gross_amount: Decimal
    document_type: str
    description: str | None
    status: str
    offset_account_code: str | None
    source_file: str
    created_at: dt.datetime
    updated_at: dt.datetime


class PartnerResponse(LineageRecord):
    partner_no: str
    name: str
    partner_type: str
    country: str | None
    vat_id: str | None
    iban: MaskedIban
    email: str | None
    contact_person: str | None
    city: str | None
    created_date: dt.date | None


class FxRateResponse(LineageRecord):
    id: int
    rate_date: dt.date
    currency: str
    rate: Decimal


class ChartOfAccountResponse(LineageRecord):
    account_code: str
    name: str
    account_type: str
    is_active: bool


class BankTransactionResponse(LineageRecord):
    id: int
    external_tx_id: str
    booking_date: dt.date
    value_date: dt.date | None
    currency: str
    amount: Decimal
    transaction_type: Literal["credit", "debit"]
    counterparty_name: str | None
    counterparty_iban: MaskedIban
    remittance_info: str | None
    document_references: list[str]
    matched_invoice_no: str | None
    account_code: str | None
    reconciliation_status: str
