-- Example queries on the reporting views. Read-only. NOT the KPI API: that is defined
-- in queries/kpi_queries.py and differs (date range, credit notes, no views).
-- Each query starts with "-- name:" and takes :date_from, :date_until and
-- :reporting_date where needed. Both ends of the date range are inclusive.
-- The connection's search_path must contain the configured schema.
--
-- SUM ignores NULL, so every EUR total comes with the number of invoices left out
-- because a rate is missing. Show it next to the total.
-- Balances ignore date_from on purpose: an old unpaid invoice is still owed. They
-- use all payments booked so far, also when reporting_date is in the past.

-- name: total_invoiced
-- total_eur = total_customer + total_supplier.
SELECT COALESCE(SUM(gross_amount_eur_signed), 0) AS total_eur,
       COALESCE(SUM(gross_amount_eur_signed) FILTER (WHERE is_supplier_invoice), 0) AS total_supplier,
       COALESCE(SUM(gross_amount_eur_signed) FILTER (WHERE is_customer_invoice), 0) AS total_customer,
       COUNT(*) FILTER (WHERE gross_amount_eur_signed IS NULL) AS without_rate
FROM vw_invoice_financials
WHERE invoice_date BETWEEN :date_from AND :date_until;

-- name: outstanding_receivables
SELECT COALESCE(SUM(pending_amount_eur_signed), 0) AS total_eur,
       COUNT(*) FILTER (WHERE pending_amount_eur_signed IS NULL) AS without_rate
FROM vw_invoice_financials
WHERE is_customer_invoice
  AND invoice_date <= :reporting_date;

-- name: outstanding_payables
SELECT COALESCE(SUM(pending_amount_eur_signed), 0) AS total_eur,
       COUNT(*) FILTER (WHERE pending_amount_eur_signed IS NULL) AS without_rate
FROM vw_invoice_financials
WHERE is_supplier_invoice
  AND invoice_date <= :reporting_date;

-- name: overdue_receivables
SELECT COALESCE(SUM(pending_amount_eur_signed), 0) AS total_eur,
       COUNT(*) FILTER (WHERE pending_amount_eur_signed IS NULL) AS without_rate
FROM vw_invoice_financials
WHERE is_customer_invoice
  AND is_open
  AND due_date < :reporting_date;

-- name: overdue_payables
SELECT COALESCE(SUM(pending_amount_eur_signed), 0) AS total_eur,
       COUNT(*) FILTER (WHERE pending_amount_eur_signed IS NULL) AS without_rate
FROM vw_invoice_financials
WHERE is_supplier_invoice
  AND is_open
  AND due_date < :reporting_date;

-- name: total_invoices
SELECT COALESCE(SUM(invoice_count), 0) AS total,
       COUNT(*) FILTER (WHERE is_credit_note) AS credit_notes
FROM vw_invoice_financials
WHERE invoice_date BETWEEN :date_from AND :date_until;

-- name: unmatched_transactions
SELECT COUNT(*) AS total
FROM bank_transactions t
WHERE booking_date BETWEEN :date_from AND :date_until
  AND t.id NOT IN (SELECT transaction_id FROM vw_invoice_payment_allocations);

-- name: import_errors
-- Days are UTC. Only the latest run of a file content counts. File-level errors are counted through their FAILED run only.
WITH runs AS (
    SELECT *
    FROM import_history
    WHERE started_at >= CAST(:date_from AS DATE)::TIMESTAMP AT TIME ZONE 'UTC'
      AND started_at < (CAST(:date_until AS DATE) + 1)::TIMESTAMP AT TIME ZONE 'UTC'
),
latest_runs AS (
    SELECT DISTINCT ON (source_file, file_hash) id
    FROM runs
    WHERE status IN ('COMPLETED', 'COMPLETED_WITH_ERRORS')
    ORDER BY source_file, file_hash, started_at DESC
),
rejected AS (
    SELECT DISTINCT e.batch_id, e.source_row
    FROM import_errors e
    JOIN latest_runs r ON r.id = e.batch_id
    WHERE e.source_row IS NOT NULL
      AND e.error_code NOT LIKE 'WARNING\_%'
)
SELECT rejected_records, failed_imports, rejected_records + failed_imports AS total
FROM (SELECT COUNT(*) AS rejected_records FROM rejected) a
CROSS JOIN (SELECT COUNT(*) AS failed_imports FROM runs WHERE status = 'FAILED') b;

-- name: last_imported
-- Started: any attempt. Completed: loaded successfully, with or without row errors.
SELECT last_import_started_at, last_import_completed_at
FROM vw_import_metrics;

-- name: latest_record
SELECT latest_invoice_date, latest_booking_date, latest_business_date,
       latest_record_changed_at
FROM vw_import_metrics;
