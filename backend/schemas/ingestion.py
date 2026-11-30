"""Validation schemas for normalized source records.

Field names are the database column names. Mapping source columns, parsing German
numbers and dates, and resolving references happen outside these schemas, so
values must already be Decimal (or a plain decimal string) and date objects.
Optionality follows database/init.sql until the source exports can be inspected.
"""

import datetime as dt
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
)


class Currency(StrEnum):
    """Supported currencies. Extend only when the source data requires it."""

    EUR = "EUR"
    USD = "USD"


class DocumentType(StrEnum):
    INVOICE = "Rechnung"
    CREDIT_NOTE = "Gutschrift"


class InvoiceDirection(StrEnum):
    RECEIVABLE = "receivable"
    PAYABLE = "payable"


class TransactionType(StrEnum):
    CREDIT = "credit"
    DEBIT = "debit"


class ReconciliationStatus(StrEnum):
    UNMATCHED = "unmatched"
    SUGGESTED = "suggested"
    MATCHED = "matched"
    MANUAL_REVIEW = "manual_review"


def _require_exact_number(value: Any) -> Any:
    """Reject floats, which are inexact, and bools, which are ints in Python."""
    if not isinstance(value, (Decimal, str, int)) or isinstance(value, bool):
        raise ValueError("must be a Decimal, a decimal string or an integer")
    return value


ExactDecimal = Annotated[Decimal, BeforeValidator(_require_exact_number)]
# Digits match the NUMERIC columns: PostgreSQL would otherwise round silently.
# Signs are moved into direction, document_type and transaction_type before.
Amount = Annotated[ExactDecimal, Field(ge=0, max_digits=14, decimal_places=2)]
# Strict: otherwise Pydantic reads numbers as Unix timestamps.
Date = Annotated[dt.date, Field(strict=True)]


def _text(max_length: int | None = None) -> Any:
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length),
    ]


Text = _text()
PartnerNo = _text(32)
AccountCode = _text(20)
Iban = _text(42)
CountryCode = _text(4)
VatId = _text(32)
InvoiceStatus = _text(32)
InvoiceNo = Annotated[
    str, StringConstraints(max_length=64, pattern=r"^(RE|ER)-\S+$")
]


class IngestionModel(BaseModel):
    # Unknown fields are reported instead of silently dropped, and error text
    # never contains customer values.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class PartnerType(StrEnum):
    CUSTOMER = "customer"
    SUPPLIER = "supplier"


class AccountType(StrEnum):
    ASSET = "asset"
    LIABILITY = "liability"
    REVENUE = "revenue"
    EXPENSE = "expense"


class PartnerRecord(IngestionModel):
    partner_no: PartnerNo
    name: Text
    partner_type: PartnerType
    country: CountryCode | None = None
    vat_id: VatId | None = None
    iban: Iban | None = None
    email: Text | None = None
    contact_person: Text | None = None
    city: Text | None = None
    created_date: Date | None = None


class ChartOfAccountRecord(IngestionModel):
    account_code: AccountCode
    name: Text
    account_type: AccountType


class InvoiceRecord(IngestionModel):
    invoice_no: InvoiceNo
    partner_no: PartnerNo | None = None
    invoice_date: Date
    due_date: Date | None = None
    currency: Currency
    direction: InvoiceDirection
    net_amount: Amount
    vat_rate_pct: Annotated[
        ExactDecimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)
    ]
    vat_amount: Amount
    gross_amount: Amount
    document_type: DocumentType
    description: str | None = None
    status: InvoiceStatus
    offset_account_code: AccountCode | None = None


class ForexRateRecord(IngestionModel):
    rate_date: Date
    currency: Currency
    rate: Annotated[
        ExactDecimal,
        Field(
            gt=0,
            max_digits=18,
            decimal_places=6,
            description="USD per 1 EUR. Divide a USD amount by it to get EUR.",
        ),
    ]


class BankTransactionRecord(IngestionModel):
    external_tx_id: Text
    booking_date: Date
    value_date: Date | None = None
    currency: Currency
    amount: Amount
    transaction_type: TransactionType
    counterparty_name: str | None = None
    counterparty_iban: Iban | None = None
    remittance_info: str | None = None
    document_references: list[InvoiceNo] = Field(default_factory=list)
    matched_invoice_no: InvoiceNo | None = None
    account_code: AccountCode | None = None
    reconciliation_status: ReconciliationStatus = ReconciliationStatus.UNMATCHED
    raw_payload: dict[str, Any] = Field(default_factory=dict)
