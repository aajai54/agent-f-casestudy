> **Updated on 30 November 2026.** Paths below are current. `charts/receivables-payables` was
> removed, as `charts/invoice-trend` contains the same amounts; `charts/outstanding-balances` was
> added. Chart response fields are those in `generate-mockapi.md`.

# Task: Implement Finance Dashboard REST API Endpoints

Implement REST API endpoints in the existing FastAPI backend to expose finance dashboard KPIs and chart data using the PostgreSQL reporting view `vw_invoice_financials`.

- PostgreSQL reporting view: `vw_invoice_financials`

First, inspect the existing project structure, database models, API conventions, and the actual columns exposed by `vw_invoice_financials`. Reuse existing implementations wherever possible.

Do not recreate the reporting view or modify source data as part of this task.

## 1. API base path

Use:

`/api/v1/dashboard/kpi`

Organize the implementation under the existing API structure. If not already present, use:
Implement a Managed False model in api to access view table as a model.

Use consistent response schemas and error handling.

## 2. Common date-range filters

All dashboard endpoints must support:

- `from_date`: optional date, ISO format `YYYY-MM-DD`
- `to_date`: optional date, ISO format `YYYY-MM-DD`

Example:

`GET /api/v1/dashboard/kpi?from_date=2026-01-01&to_date=2026-10-31`

Rules:
- Both dates are optional.
- If neither is supplied, use all available historical data for invoice-based metrics.
- If only `from_date` is supplied, filter from that date onward.
- If only `to_date` is supplied, filter through that date.
- Both boundaries are inclusive.
- Return HTTP 422 if `from_date` is later than `to_date`.
- Use the correct date column for each metric.
- Do not apply invoice-date filtering to metrics that should use bank booking dates or import timestamps.

For outstanding balances, include all invoices issued on or before the selected reporting date, even if they were issued before `from_date`. The date range should control invoice activity metrics, while outstanding balances represent the position as of the selected reporting date.

Define the reporting date as `to_date` when supplied, otherwise `CURRENT_DATE`.

## 3. Endpoint 1: Dashboard KPI summary

### Endpoint

`GET /api/v1/dashboard/kpi`

### Purpose

Return all 10 top-level dashboard KPIs in one response.

### Required response

```json
{
  "period": {
    "from_date": "2026-01-01",
    "to_date": "2026-10-31",
    "reporting_date": "2026-10-31"
  },
  "currency": "EUR",
  "metrics": {
    "total_invoiced_eur": 1250000.50,
    "outstanding_receivables_eur": 150000.00,
    "outstanding_payables_eur": 85000.00,
    "overdue_receivables_eur": 25000.00,
    "overdue_payables_eur": 12000.00,
    "total_invoices": 450,
    "unmatched_transactions": 28,
    "import_errors": 5,
    "last_imported_at": "2026-10-31T14:30:00Z",
    "latest_record_at": "2026-10-31T13:45:00Z"
  }
}
```

The numbers above are illustrative only. Never hardcode them.

### Metric definitions

1. `total_invoiced_eur`
   - Sum of signed gross invoice amounts converted to EUR.
   - Filter using `invoice_date`.
   - Include invoices and credit notes.
   - Apply the agreed credit-note sign convention.

2. `outstanding_receivables_eur`
   - Sum of outstanding EUR balances for customer invoices.
   - Include all invoices issued on or before the reporting date.
   - Exclude fully settled invoices.
   - Apply the credit-note sign convention.

3. `outstanding_payables_eur`
   - Sum of outstanding EUR balances for supplier invoices.
   - Use the same reporting-date logic.

4. `overdue_receivables_eur`
   - Outstanding customer invoice balances where `due_date` is earlier than the reporting date.
   - Exclude fully paid invoices.

5. `overdue_payables_eur`
   - Outstanding supplier invoice balances where `due_date` is earlier than the reporting date.
   - Exclude fully paid invoices.

6. `total_invoices`
   - Count invoices and credit notes.
   - Filter by `invoice_date`.

7. `unmatched_transactions`
   - Count bank transactions without a confirmed invoice match.
   - Use `bank_transactions` directly.
   - Include transactions with unmatched, suggested, or manual-review status according to the agreed definition.
   - Do not count transactions marked matched with a valid invoice association.

8. `import_errors`
   - Count rejected or failed source records.
   - Use `import_errors` and `import_history`.
   - Avoid counting the same failure more than once.
   - Apply the import timestamp date range, not invoice dates.

9. `last_imported_at`
   - Latest successful or completed import timestamp.
   - Use `import_history.completed_at`.
   - Clearly distinguish completed imports from failed or running imports.

10. `latest_record_at`
    - Latest available business record timestamp across supported imported datasets.
    - Inspect actual source tables and available timestamps.
    - If a reliable overall timestamp cannot be calculated, return separate latest invoice, bank transaction, partner, and FX record timestamps instead of inventing one.

### Missing FX rates

- Do not silently treat missing EUR values as zero.
- Add an additional metric `records_missing_fx_rate` if possible.
- Ensure users can identify incomplete financial totals.
- Return a consistent null or documented partial-total policy where FX data is missing.

## 4. Endpoint 2: Invoice financial summary

### Endpoint

`GET /api/v1/dashboard/invoices/summary`

Return:
- Total invoice count
- Total invoice gross amount in EUR
- Customer invoice value in EUR
- Supplier invoice value in EUR
- Credit note value in EUR
- Fully paid invoice count
- Partially paid invoice count
- Pending invoice count
- Overdue invoice count
- Total pending amount in EUR
- Total paid amount in EUR
- Missing FX rate count

Support:
- `from_date`
- `to_date`
- `partner_type` (customer/supplier)
- `transaction_status`
- `invoice_type`

Use `vw_invoice_financials`.

## 5. Endpoint 3: Invoice trend chart

### Endpoint

`GET /api/v1/dashboard/charts/invoice-trend`

Return monthly invoice values grouped by invoice date.

Response example:

```json
{
  "items": [
    {
      "period": "2026-01",
      "customer_amount_eur": 120000.00,
      "supplier_amount_eur": 80000.00,
      "total_amount_eur": 200000.00,
      "invoice_count": 45
    }
  ]
}
```

Requirements:
- Support date range.
- Group by month.
- Separate customer and supplier invoice amounts.
- Apply credit-note sign convention.
- Return zero values for missing months where practical.
- Sort chronologically.

## 6. Endpoint 4: Invoice status distribution

### Endpoint

`GET /api/v1/dashboard/charts/invoice-payment-status`

Return invoice count and amount grouped by `transaction_status`.

Include:
- Completed
- Partially completed
- Pending
- Overpaid
- Requires review

Response example:

```json
{
  "items": [
    {
      "status": "completed",
      "invoice_count": 120,
      "amount_eur": 250000.00
    }
  ]
}
```

Use `vw_invoice_financials`.

## 7. Endpoint 5: Receivables and payables trend

### Endpoint

Removed; was `GET /api/v1/dashboard/charts/receivables-payables`

Return monthly customer and supplier invoice values.

Response example:

```json
{
  "items": [
    {
      "period": "2026-01",
      "receivables_eur": 120000.00,
      "payables_eur": 80000.00
    }
  ]
}
```

Use invoice date for monthly activity.

Do not label invoice values as cash flow or actual outstanding balance. If showing outstanding balance trends, use a clearly defined historical snapshot or payment-allocation data. Do not reconstruct historical outstanding balances from current payment status without sufficient transaction history.

## 8. Endpoint 6: Overdue invoice ageing

### Endpoint

`GET /api/v1/dashboard/charts/overdue-ageing`

Return outstanding invoice balances grouped by overdue age:

- Not overdue
- 1–30 days
- 31–60 days
- 61–90 days
- More than 90 days

Response example:

```json
{
  "reporting_date": "2026-10-31",
  "items": [
    {
      "age_bucket": "1-30 days",
      "customer_amount_eur": 15000.00,
      "supplier_amount_eur": 5000.00,
      "invoice_count": 12
    }
  ]
}
```

Requirements:
- Use `due_date` and outstanding EUR balance.
- Calculate days overdue relative to reporting date.
- Exclude fully paid invoices.
- Include customer and supplier breakdown.
- Do not use the invoice date as the overdue calculation date.

## 9. Endpoint 7: Top customers

### Endpoint

`GET /api/v1/dashboard/charts/top-customers`

Return the top 10 customers ranked by signed gross invoice value in EUR.

Response:

```json
{
  "items": [
    {
      "partner_number": "K00001",
      "partner_name": "Example Customer",
      "invoice_count": 20,
      "total_invoiced_eur": 150000.00,
      "outstanding_amount_eur": 25000.00
    }
  ]
}
```

Requirements:
- Support date range.
- Add optional `limit`, default 10, maximum 100.
- Aggregate by partner.
- Sort by total invoiced EUR descending.
- Exclude suppliers.

## 10. Endpoint 8: Top suppliers

### Endpoint

`GET /api/v1/dashboard/charts/top-suppliers`

Return the top 10 suppliers ranked by signed gross invoice value in EUR.

Use the same response structure as top customers.

Requirements:
- Exclude customers.
- Support date range.
- Add optional `limit`, default 10, maximum 100.
- Sort by total invoiced EUR descending.

## 11. Endpoint 9: Bank transaction matching status

### Endpoint

`GET /api/v1/dashboard/charts/bank-reconciliation`

Return bank transaction count and EUR value grouped by reconciliation status.

Include:
- Matched
- Suggested
- Unmatched
- Manual review

Response:

```json
{
  "items": [
    {
      "status": "matched",
      "transaction_count": 150,
      "total_amount_eur": 250000.00
    }
  ]
}
```

Requirements:
- Use `bank_transactions` or an existing bank transaction reporting view.
- Use booking date for date-range filtering.
- Convert amounts to EUR using historical booking-date FX rates.
- Do not count a transaction as confirmed matched if `matched_invoice_no` is NULL.
- Surface missing FX rate counts.
- Do not join the raw transaction table to the invoice view for aggregation.

## 12. Endpoint 10: Import history and migration results

### Endpoint

`GET /api/v1/dashboard/charts/import-results`

Return import statistics grouped by source file.

Response:

```json
{
  "items": [
    {
      "source_file": "invoices.csv",
      "records_read": 1000,
      "records_loaded": 980,
      "records_inserted": 800,
      "records_updated": 180,
      "records_skipped": 10,
      "records_rejected": 10,
      "import_errors": 10,
      "last_imported_at": "2026-10-31T14:30:00Z",
      "status": "COMPLETED_WITH_ERRORS"
    }
  ]
}
```

Requirements:
- Use `import_history` and `import_errors`.
- Support date range using import timestamps.
- Aggregate without duplicating batch-level statistics.
- Return the most recent import status per source file.
- Do not expose `raw_record` or sensitive source data.

## 13. Optional endpoint: Dashboard filter metadata

### Endpoint

`GET /api/v1/dashboard/filters`

Return values needed by the frontend filter controls:

- Available invoice types
- Available transaction statuses
- Available partner types
- Available currencies
- Earliest invoice date
- Latest invoice date

Use distinct values from the actual database.

## 14. Database query implementation

Use SQLAlchemy 2.x and parameterized SQL.

Requirements:
- Use the existing database session dependency.
- Use SQL aggregation rather than fetching all records into Python.
- Use `vw_invoice_financials` for invoice-based calculations.
- Query `bank_transactions` separately for bank metrics.
- Query `import_history` and `import_errors` separately for import metrics.
- Do not create N+1 queries.
- Do not perform unnecessary joins.
- Avoid duplicated totals caused by one-to-many relationships.
- Use `COALESCE` only where zero is the correct business meaning. Preserve NULL for missing FX conversions.
- Ensure all monetary calculations use PostgreSQL NUMERIC.
- Return financial values rounded to two decimal places.
- Ensure deterministic ordering for chart results.

Use SQLAlchemy `text()` for complex SQL if necessary, with all filter values passed as bind parameters. Do not construct SQL by concatenating user-supplied values.

## 15. Pydantic response schemas

Create response schemas for:
- Dashboard period
- Dashboard KPI metrics
- Invoice summary
- Invoice trend
- Invoice status distribution
- Receivables/payables trend
- Overdue ageing
- Top customer/supplier
- Transaction matching status
- Import results
- Filter metadata

Use Pydantic v2 conventions.

Use:
- `Decimal` for monetary values.
- `date` for dates.
- `datetime` for timestamps.
- Optional types for fields that can legitimately be NULL.

Keep the response structures consistent and documented.

## 16. API error handling

Implement:
- HTTP 422 for invalid date ranges or invalid query parameters.
- HTTP 500 for unexpected database failures, with appropriate server-side logging.
- Do not expose SQL statements, database credentials, raw records, or stack traces to API consumers.
- Do not return fabricated fallback financial values if a query fails.

## 17. Authentication

Use the existing `login_required` dependency if available.

If authentication is not yet implemented, use the existing placeholder dependency consistently across