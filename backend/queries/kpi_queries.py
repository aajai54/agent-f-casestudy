"""SQL of GET /api/v1/dashboard/kpi. Reads tables only, never a view.

Invoiced totals cover the range from_date to to_date (inclusive, may be NULL) of
invoice_date. Balances are a position: every invoice issued up to reference_date,
however old. booking_date is never restricted, so later payments still count.

EUR       amount / rate, with the latest rate on or before the date. Invoices use
          invoice_date. Payments in the invoice's currency use the invoice's rate, so
          exchange differences never look like open amounts; others use booking_date.
Missing   If a needed rate is missing, the total is NULL: unknown, not zero or partial.
Payments  Credits settle receivable documents and debits settle payable ones. A payment
          belongs to its confirmed invoice ('matched' with matched_invoice_no) or, while
          'unmatched', to the invoices in its document_references. With several of them
          it counts only if their gross amounts add up to it exactly, and each gets its
          own gross amount. 'suggested' and 'manual_review' wait for a decision.
"""

from sqlalchemy import text

# Latest rate on or before the day, as units of the currency per 1 EUR.
_RATE = """
CASE WHEN {currency} = 'EUR' THEN 1::NUMERIC ELSE (
    SELECT f.rate FROM fx_rates f
    WHERE f.currency = {currency} AND f.rate_date <= {day}
    ORDER BY f.rate_date DESC
    LIMIT 1
) END
"""
_INVOICE_RATE = _RATE.format(currency="i.currency", day="i.invoice_date")
_PAYMENT_RATE = _RATE.format(currency="p.currency", day="p.booking_date")

_DOCUMENTS = f"""
rated AS (
    SELECT
        i.invoice_no, i.invoice_date, i.due_date, i.currency, i.direction, i.gross_amount,
        i.document_type = 'Gutschrift' AS is_credit_note,
        {_INVOICE_RATE} AS rate
    FROM invoices i
    WHERE {{selection}}
),
documents AS (
    SELECT
        r.*,
        ROUND(r.gross_amount / r.rate, 2) AS gross_eur,
        CASE WHEN r.is_credit_note THEN -1 ELSE 1 END
            * ROUND(r.gross_amount / r.rate, 2) AS signed_eur
    FROM rated r
)
"""

_IN_RANGE = _DOCUMENTS.format(
    selection="""(CAST(:from_date AS DATE) IS NULL OR i.invoice_date >= CAST(:from_date AS DATE))
      AND (CAST(:to_date AS DATE) IS NULL OR i.invoice_date <= CAST(:to_date AS DATE))"""
)
_UP_TO_REFERENCE_DATE = _DOCUMENTS.format(
    selection="i.invoice_date <= CAST(:reference_date AS DATE)"
)

_PAYMENTS = f"""
candidates AS (
    SELECT
        t.id, t.currency, t.booking_date, t.amount, n.invoice_no, i.gross_amount,
        COUNT(*) OVER w AS named,
        BOOL_AND(i.invoice_no IS NOT NULL AND (
            i.direction = 'receivable' AND t.transaction_type = 'credit'
            OR i.direction = 'payable' AND t.transaction_type = 'debit'
        )) OVER w AS all_fit,
        BOOL_AND(i.currency = t.currency) OVER w AS one_currency,
        SUM(i.gross_amount) OVER w AS named_total
    FROM bank_transactions t
    CROSS JOIN LATERAL (
        SELECT t.matched_invoice_no AS invoice_no
        WHERE t.reconciliation_status = 'matched' AND t.matched_invoice_no IS NOT NULL
        UNION ALL
        SELECT DISTINCT reference
        FROM unnest(t.document_references) AS reference
        WHERE t.reconciliation_status = 'unmatched'
    ) n
    LEFT JOIN invoices i ON i.invoice_no = n.invoice_no
    WINDOW w AS (PARTITION BY t.id)
),
payments AS (
    SELECT
        id, currency, booking_date, invoice_no,
        CASE WHEN named = 1 THEN amount ELSE gross_amount END AS amount
    FROM candidates
    WHERE all_fit AND (named = 1 OR one_currency AND named_total = amount)
),
paid AS (
    -- One row per invoice before the join, so payments never multiply invoices.
    SELECT
        p.invoice_no,
        SUM(p.amount) FILTER (WHERE p.currency = d.currency) AS same_currency,
        SUM(ROUND(p.amount / {_PAYMENT_RATE}, 2)) FILTER (WHERE p.currency <> d.currency) AS other_eur,
        BOOL_OR(p.currency <> d.currency AND ({_PAYMENT_RATE}) IS NULL) AS missing_rate
    FROM payments p
    JOIN documents d ON d.invoice_no = p.invoice_no
    GROUP BY p.invoice_no
),
balances AS (
    SELECT
        d.*,
        CASE WHEN b.missing_rate THEN NULL
             ELSE ROUND((d.gross_amount - COALESCE(b.same_currency, 0)) / d.rate, 2)
                  - COALESCE(b.other_eur, 0)
        END AS open_eur
    FROM documents d
    LEFT JOIN paid b ON b.invoice_no = d.invoice_no
)
"""


def _total(column: str, condition: str) -> str:
    return f"""
        CASE WHEN COUNT(*) FILTER (WHERE ({condition}) AND {column} IS NULL) > 0 THEN NULL
             ELSE COALESCE(SUM({column}) FILTER (WHERE {condition}), 0.00)
        END"""


# Every document is on exactly one side. Credit notes are payable.
_RECEIVABLE = "direction = 'receivable'"
_PAYABLE = "direction = 'payable'"
_OVERDUE = "due_date < CAST(:reference_date AS DATE)"

# Only constants above are formatted into the SQL; every value is a bind parameter.
INVOICE_KPIS = text(
    f"""
WITH {_IN_RANGE}
SELECT
    COUNT(*) AS total_invoices,
    {_total("signed_eur", "TRUE")} AS total_invoiced_eur,
    {_total("gross_eur", _RECEIVABLE)} AS total_receivables,
    MAX(invoice_date)::TIMESTAMP AT TIME ZONE 'UTC' AS latest_record_at
FROM documents
"""
)

BALANCE_KPIS = text(
    f"""
WITH {_UP_TO_REFERENCE_DATE}, {_PAYMENTS}
SELECT
    {_total("open_eur", _RECEIVABLE)} AS outstanding_receivables_eur,
    {_total("open_eur", _PAYABLE)} AS outstanding_payables_eur,
    {_total("open_eur", f"{_RECEIVABLE} AND {_OVERDUE}")} AS overdue_receivables_eur,
    {_total("open_eur", f"{_PAYABLE} AND {_OVERDUE}")} AS overdue_payables_eur
FROM balances
"""
)

# Independent of the date range. Warnings are not errors. Rejections count for the latest
# successful run of a file content only, so a retry does not count them again; a
# file-level error describes a FAILED run and counts as that run.
IMPORT_KPIS = text(
    r"""
WITH latest_runs AS (
    SELECT DISTINCT ON (source_file, file_hash) id
    FROM import_history
    WHERE status IN ('COMPLETED', 'COMPLETED_WITH_ERRORS')
    ORDER BY source_file, file_hash, started_at DESC, id
)
SELECT
    (SELECT COUNT(*)
     FROM import_errors e
     JOIN latest_runs r ON r.id = e.batch_id
     WHERE e.source_row IS NOT NULL AND e.error_code NOT LIKE 'WARNING\_%')
    + (SELECT COUNT(*) FROM import_history WHERE status = 'FAILED') AS import_errors,
    (SELECT MAX(completed_at) FROM import_history
     WHERE status IN ('COMPLETED', 'COMPLETED_WITH_ERRORS')) AS last_imported_at
"""
)

# TODO: count transactions without a full invoice match once the rules for partial
# payments are decided. Until then this is a placeholder, not a result.
UNMATCHED_TRANSACTIONS_PLACEHOLDER = 0
