"""Import of bank_transactions.json.

Matching to invoices and accounts is reconciliation and not part of the import.
The account IBAN and currency of the statement are kept in raw_payload.
"""

import re
from typing import Any

from ingestion import normalize
from ingestion.base import EntitySpec
from schemas.ingestion import BankTransactionRecord, TransactionType

# The whole number or nothing: RE-1-2x must not be read as RE-1. The upgrade in
# database/init.sql uses the same pattern.
DOCUMENT_REFERENCE = re.compile(r"\b((?:RE|ER)-[A-Z0-9]+(?:-[A-Z0-9]+)*)(?!-?\w)")


def extract_references(text: str | None) -> list[str]:
    """Invoice numbers in a free text, each once, in order of appearance."""
    return list(dict.fromkeys(DOCUMENT_REFERENCE.findall(text or "")))


def derive(values: dict[str, Any], errors: dict[str, str]) -> None:
    """Move the sign into transaction_type. The original stays in raw_payload."""
    values["document_references"] = extract_references(values.get("remittance_info"))
    amount = values.get("amount")
    if amount is None:
        return
    if amount == 0:
        errors["amount"] = "must not be zero, as it is neither credit nor debit"
    values["transaction_type"] = TransactionType.DEBIT if amount < 0 else TransactionType.CREDIT
    values["amount"] = abs(amount)


SPEC = EntitySpec(
    table="bank_transactions",
    model=BankTransactionRecord,
    key=("external_tx_id",),
    normalizers={
        "external_tx_id": normalize.text,
        "booking_date": normalize.date,
        "value_date": normalize.date,
        "amount": normalize.plain_decimal,
        "currency": normalize.text,
        "counterparty_name": normalize.text,
        "counterparty_iban": normalize.text,
        "remittance_info": normalize.text,
    },
    derive=derive,
    raw_column="raw_payload",
)
