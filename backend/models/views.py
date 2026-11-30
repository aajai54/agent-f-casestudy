"""Read-only models of reporting views ("managed = False").

They use their own metadata, separate from the tables, and nothing ever creates or
changes a view from here: database/init.sql owns the definition.
"""

import datetime as dt
from decimal import Decimal

from sqlalchemy import Numeric, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class ViewBase(DeclarativeBase):
    type_annotation_map = {str: Text, Decimal: Numeric}


class InvoiceFinancials(ViewBase):
    """The columns of vw_invoice_financials that the dashboard uses."""

    __tablename__ = "vw_invoice_financials"

    # A view has no primary key; the invoice number is unique in it.
    invoice_number: Mapped[str] = mapped_column(primary_key=True)
    invoice_date: Mapped[dt.date]
    due_date: Mapped[dt.date | None]
    invoice_type: Mapped[str]
    partner_number: Mapped[str | None]
    partner_name: Mapped[str | None]
    partner_type: Mapped[str | None]
    currency: Mapped[str]
    transaction_status: Mapped[str]
    is_customer_invoice: Mapped[bool]
    is_supplier_invoice: Mapped[bool]
    is_credit_note: Mapped[bool]
    is_open: Mapped[bool]
    direction: Mapped[str]
    # Unpaid amount on the document's own side; credit notes are positive payables.
    balance_eur: Mapped[Decimal | None]
    is_outstanding: Mapped[bool]
    is_missing_fx_rate: Mapped[bool]
    gross_amount_eur: Mapped[Decimal | None]
    gross_amount_eur_signed: Mapped[Decimal | None]
    paid_amount_eur: Mapped[Decimal | None]
    pending_amount_eur_signed: Mapped[Decimal | None]
