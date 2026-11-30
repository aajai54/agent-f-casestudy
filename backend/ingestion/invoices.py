"""Import of invoices.csv and invoices_delta_[DATE].csv."""

from decimal import Decimal
from typing import Any

from ingestion import normalize
from ingestion.base import EntitySpec, Issue
from ingestion.validation import Candidate, validate
from schemas.ingestion import DocumentType, InvoiceDirection, InvoiceRecord

# One cent, for independently rounded amounts. A warning, not a rejection: the
# source's rounding convention is not confirmed.
TOTAL_TOLERANCE = Decimal("0.01")
AMOUNTS = ("net_amount", "vat_amount", "gross_amount")
COMPARED = ("currency", *AMOUNTS)

DUPLICATE = "DUPLICATE"
CORRECTED = "Added Corrected Data"
LATEST = "Added Latest Record"
INVALID = "Invalid Data"


def derive(values: dict[str, Any], errors: dict[str, str]) -> None:
    """Set the direction and make the amounts positive.

    A credit note loses its sign, because document_type keeps the meaning. A negative
    invoice or mixed signs have no such marker, so they are reported, not flipped.
    """
    document_type = values.get("document_type")
    if document_type and values.get("invoice_no"):
        payable = document_type == DocumentType.CREDIT_NOTE or values["invoice_no"].startswith("ER-")
        values["direction"] = InvoiceDirection.PAYABLE if payable else InvoiceDirection.RECEIVABLE
    amounts = [values[name] for name in AMOUNTS if values.get(name) is not None]
    if any(amount < 0 for amount in amounts):
        if any(amount > 0 for amount in amounts):
            errors["gross_amount"] = "net, VAT and gross have different signs"
        elif document_type != DocumentType.CREDIT_NOTE:
            errors["gross_amount"] = "only a Gutschrift may have negative amounts"
    for name in AMOUNTS:
        if values.get(name) is not None:
            values[name] = abs(values[name])


def _same_amount(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return all(a[name] == b[name] for name in COMPARED)


def _decide(a: Candidate, b: Candidate) -> tuple[Candidate, Candidate, str] | str:
    """Return (kept, other, code), or why the two rows contradict each other.

    `a` is the row kept so far. Dates are compared after normalization.
    """
    rank = [row.values["status"] == "corrected" for row in (a, b)]
    if _same_amount(a.values, b.values):
        if a.values["invoice_date"] != b.values["invoice_date"]:
            return "same amount but different invoice dates"
        return (b, a, DUPLICATE) if rank[1] and not rank[0] else (a, b, DUPLICATE)
    if rank[0] != rank[1]:
        return (a, b, CORRECTED) if rank[0] else (b, a, CORRECTED)
    if a.values["status"] == b.values["status"]:
        later = max(a, b, key=lambda row: row.source.row)
        return later, a if later is b else b, LATEST
    return "different amounts, and the status does not show which is right"


def resolve(group: list[Candidate]) -> tuple[Candidate | None, list[tuple[Candidate, Issue]]]:
    """Choose among rows with the same invoice number. Invalid rows never compete."""
    losers: list[tuple[Candidate, Issue]] = []
    valid: list[Candidate] = []
    for row in group:
        problem = validate(SPEC, row)
        if isinstance(problem, Issue):
            losers.append((row, problem))
        else:
            valid.append(row)
    # Corrected rows first, so the result does not depend on the order in the file.
    valid.sort(key=lambda row: (row.values["status"] != "corrected", row.source.row))
    if not valid:
        return None, losers
    kept = valid[0]
    decided: list[tuple[Candidate, str]] = []
    for row in valid[1:]:
        decision = _decide(kept, row)
        if isinstance(decision, str):
            rows = ", ".join(str(r) for r in sorted(c.source.row for c in valid))
            issue = Issue(INVALID, f"Conflicting rows {rows} for one invoice number: {decision}.")
            return None, losers + [(candidate, issue) for candidate in valid]
        kept, other, code = decision
        decided.append((other, code))
    for row, code in decided:
        losers.append((row, Issue(code, f"Row {kept.source.row} of the same invoice was kept.")))
    return kept, losers


def compare_stored(stored: Any, values: dict[str, Any]) -> tuple[bool, Issue | None]:
    """The same rules against an invoice loaded from an earlier file.

    With equal amounts, a later file may update the other fields.
    """
    if _same_amount(stored, values):
        return True, None
    was_corrected, is_corrected = stored["status"] == "corrected", values["status"] == "corrected"
    if was_corrected and not is_corrected:
        return False, Issue(CORRECTED, "The stored corrected invoice was kept.")
    if is_corrected and not was_corrected:
        return True, Issue(CORRECTED, "Replaced by a corrected invoice from a later file.")
    if stored["status"] == values["status"]:
        return True, Issue(LATEST, "Replaced by a later file with another amount.")
    return False, Issue(
        INVALID,
        "Amount differs from the stored invoice, and the status does not show which is right.",
    )


def warnings(record: InvoiceRecord) -> list[Issue]:
    issues = []
    if record.partner_no is None:
        issues.append(Issue("WARNING_NO_PARTNER", "Invoice has no partner number."))
    difference = record.net_amount + record.vat_amount - record.gross_amount
    if abs(difference) > TOTAL_TOLERANCE:
        issues.append(
            Issue("WARNING_TOTAL_MISMATCH", "Net plus VAT differs from gross.")
        )
    return issues


SPEC = EntitySpec(
    table="invoices",
    model=InvoiceRecord,
    key=("invoice_no",),
    normalizers={
        "invoice_no": normalize.text,
        "partner_no": normalize.text,
        "invoice_date": normalize.date,
        "due_date": normalize.date,
        "currency": normalize.text,
        "net_amount": normalize.german_decimal,
        "vat_rate_pct": normalize.german_decimal,
        "vat_amount": normalize.german_decimal,
        "gross_amount": normalize.german_decimal,
        "document_type": normalize.text,
        "description": normalize.text,
        "status": normalize.text,
    },
    references={"partner_no": ("partners", "partner_no")},
    warnings=warnings,
    # Decided by finance: a corrected invoice always beats its open version.
    precedence=("status", "corrected", "open"),
    derive=derive,
    resolve=resolve,
    compare_stored=compare_stored,
    invalid_code=INVALID,
)
