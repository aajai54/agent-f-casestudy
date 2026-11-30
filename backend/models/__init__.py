"""SQLAlchemy models for the tables created by database/init.sql.

They are used for reading. The schema is owned by init.sql, never by these models,
and is found through the connection's search_path.
"""

import datetime as dt
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import CHAR, BigInteger, DateTime, Numeric, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {
        str: Text,
        dt.datetime: DateTime(timezone=True),
        Decimal: Numeric(14, 2),
        dict[str, Any]: JSONB,
    }


class Lineage:
    batch_id: Mapped[UUID | None]
    source_file: Mapped[str]
    source_row: Mapped[int]
    created_at: Mapped[dt.datetime]
    updated_at: Mapped[dt.datetime]


class User(Base):
    """Credential and session columns are deliberately not mapped."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(CITEXT)
    created_at: Mapped[dt.datetime]


class ImportHistory(Base):
    __tablename__ = "import_history"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    batch_name: Mapped[str]
    source_file: Mapped[str]
    file_hash: Mapped[str] = mapped_column(CHAR(64))
    source_format: Mapped[str]
    imported_by: Mapped[UUID | None]
    status: Mapped[str]
    records_read: Mapped[int]
    records_loaded: Mapped[int]
    records_flagged: Mapped[int]
    records_inserted: Mapped[int]
    records_updated: Mapped[int]
    records_skipped: Mapped[int]
    records_rejected: Mapped[int]
    summary: Mapped[str | None]
    started_at: Mapped[dt.datetime]
    completed_at: Mapped[dt.datetime | None]


class ImportError_(Base):
    """Named to avoid hiding Python's ImportError."""

    __tablename__ = "import_errors"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    batch_id: Mapped[UUID]
    source_file: Mapped[str]
    source_row: Mapped[int | None]
    business_key: Mapped[str | None]
    error_code: Mapped[str] = mapped_column(String(64))
    error_message: Mapped[str]
    # Deferred: confidential, and only read when asked for explicitly.
    raw_record: Mapped[Any | None] = mapped_column(JSONB, deferred=True)
    created_at: Mapped[dt.datetime]


class ChartOfAccount(Lineage, Base):
    __tablename__ = "chart_of_accounts"

    account_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str]
    account_type: Mapped[str] = mapped_column(String(32))
    is_active: Mapped[bool]


class Partner(Lineage, Base):
    __tablename__ = "partners"

    partner_no: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str]
    partner_type: Mapped[str] = mapped_column(String(16))
    country: Mapped[str | None] = mapped_column(String(4))
    vat_id: Mapped[str | None] = mapped_column(String(32))
    iban: Mapped[str | None] = mapped_column(String(42))
    email: Mapped[str | None] = mapped_column(CITEXT)
    contact_person: Mapped[str | None]
    city: Mapped[str | None]
    created_date: Mapped[dt.date | None]


class FxRate(Lineage, Base):
    __tablename__ = "fx_rates"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    rate_date: Mapped[dt.date]
    currency: Mapped[str] = mapped_column(String(8))
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 6))


class Invoice(Lineage, Base):
    __tablename__ = "invoices"

    invoice_no: Mapped[str] = mapped_column(String(64), primary_key=True)
    partner_no: Mapped[str | None] = mapped_column(String(32))
    invoice_date: Mapped[dt.date]
    due_date: Mapped[dt.date | None]
    currency: Mapped[str] = mapped_column(String(8))
    direction: Mapped[str] = mapped_column(String(16))
    net_amount: Mapped[Decimal]
    vat_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    vat_amount: Mapped[Decimal]
    gross_amount: Mapped[Decimal]
    document_type: Mapped[str] = mapped_column(String(32))
    description: Mapped[str | None]
    status: Mapped[str] = mapped_column(String(32))
    offset_account_code: Mapped[str | None] = mapped_column(String(20))


class BankTransaction(Lineage, Base):
    __tablename__ = "bank_transactions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    external_tx_id: Mapped[str]
    booking_date: Mapped[dt.date]
    value_date: Mapped[dt.date | None]
    currency: Mapped[str] = mapped_column(String(8))
    amount: Mapped[Decimal]
    transaction_type: Mapped[str] = mapped_column(String(16))
    counterparty_name: Mapped[str | None]
    counterparty_iban: Mapped[str | None] = mapped_column(String(42))
    remittance_info: Mapped[str | None]
    document_references: Mapped[list[str]] = mapped_column(ARRAY(Text))
    matched_invoice_no: Mapped[str | None] = mapped_column(String(64))
    account_code: Mapped[str | None] = mapped_column(String(20))
    reconciliation_status: Mapped[str] = mapped_column(String(24))
    raw_payload: Mapped[dict[str, Any]] = mapped_column(deferred=True)
