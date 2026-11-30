# API handoff

State: 30 November 2026, uncommitted. Covers the KPI refactoring and the invoice, bank
transaction and chart changes before it. Base path: `/api/v1`. Live schema: `/docs`.

## 1. What changed

| Area | Change |
| --- | --- |
| **Modified** | `GET /dashboard/kpi`: calculated by SQL on tables, without views. Envelope (`period`, `currency`, `metrics`) unchanged, content of `metrics` changed |
| **Modified** | `GET /invoices`: new `direction`; `batch_id` and `source_row` removed; amounts never negative |
| **Modified** | `GET /bank-transactions`: new `transaction_type`, `document_references`; `amount` never negative |
| **Modified** | `GET /import-errors`: new values of `error_code` for invoices (section 3) |
| **Added** | `GET /dashboard/charts/outstanding-balances` |
| **Renamed** | `charts/invoice-status` to `charts/invoice-payment-status`, `charts/transaction-matching` to `charts/bank-reconciliation`, `dashboard/top-customers` and `top-suppliers` to `dashboard/charts/...` |
| **Removed** | `GET /dashboard/summary` (use `/dashboard/kpi`), all of `/charts/*` (mock data), `charts/receivables-payables`. They return 404 |

Code of the KPI endpoint: SQL in `backend/queries/kpi_queries.py`, execution in
`backend/api/dashboard_queries.py`, schema in `backend/schemas/dashboard.py`, route in
`backend/api/dashboard.py`. The views stay in `init.sql`, because the charts,
`invoices/summary` and `filters` use them.

### Breaking for API clients

- `metrics` no longer contains `total_customer_eur`, `total_supplier_eur`,
  `latest_invoice_date`, `latest_booking_date`, `latest_fx_rate_date`,
  `latest_partner_date` and `records_missing_fx_rate`.
- KPI amounts are JSON numbers. All other endpoints still send decimal strings.
- KPI balances include all invoices up to `reporting_date`, like the charts. They deduct
  overpayments, which the charts leave out, so they can differ by those.
- `latest_record_at` is an invoice date. It used to be a change timestamp.
- The sign of an amount is gone. Use `transaction_type` or `document_type` if needed;
  totals are calculated by the backend.

## 2. Endpoints

All endpoints are `GET` without a request body.

**Headers and authentication:** none required. `login_required` is applied to every route
but currently allows every request. When it is implemented, requests without a valid
session will get 401. Do not expose the API beyond localhost until then.

### GET /api/v1/dashboard/kpi

| Query parameter | Type | Rule |
| --- | --- | --- |
| `from_date` | `YYYY-MM-DD` | Optional, inclusive. Filters the invoiced totals by `invoice_date`; no effect on balances |
| `to_date` | `YYYY-MM-DD` | Optional, inclusive. Also the `reporting_date` of balances |

Response 200 (values are examples):

```json
{
  "period": {
    "from_date": "2026-05-30",
    "to_date": "2026-11-30",
    "reporting_date": "2026-11-30"
  },
  "currency": "EUR",
  "metrics": {
    "total_invoices": 4,
    "total_invoiced_eur": 350.0,
    "total_receivables": 300.0,
    "outstanding_receivables_eur": 1150.0,
    "outstanding_payables_eur": 110.0,
    "overdue_receivables_eur": 1150.0,
    "overdue_payables_eur": 30.0,
    "unmatched_transactions": 0,
    "import_errors": 5,
    "last_imported_at": "2026-10-31T14:30:00Z",
    "latest_record_at": "2026-10-31T00:00:00Z"
  }
}
```

| Field | Type | Definition |
| --- | --- | --- |
| `period.from_date`, `to_date` | date or null | As requested |
| `period.reporting_date` | date | `to_date`, else the database's current date |
| `total_invoices` | integer | Invoices and credit notes in the range |
| `total_invoiced_eur` | number or null | Customer + supplier invoices - credit notes |
| `total_receivables` | number or null | Customer invoices, without credit notes |
| `outstanding_receivables_eur` | number or null | Customer invoices - matched `credit` payments, for **all** documents up to `reporting_date` |
| `outstanding_payables_eur` | number or null | Supplier invoices + credit notes - matched `debit` payments, for **all** documents up to `reporting_date` |
| `overdue_receivables_eur` | number or null | Part of outstanding receivables with `due_date` before `reporting_date` |
| `overdue_payables_eur` | number or null | Part of outstanding payables with `due_date` before `reporting_date` |
| `unmatched_transactions` | integer | **Placeholder, always 0.** Show it as not available |
| `import_errors` | integer | Rejected rows of the latest successful run per file content, plus failed runs. No warnings. Not filtered by date |
| `last_imported_at` | UTC timestamp or null | Completion of the latest successful import. Not filtered by date |
| `latest_record_at` | UTC timestamp or null | Latest `invoice_date` in the range, at 00:00 UTC |

`null` amount: an exchange rate it needs is missing. Show it as not available, not as 0.
Without invoices in the range, invoiced totals are `0.0` and `latest_record_at` is `null`;
balances can still be non-zero.

### Charts

> **Superseded** by `prompts/handoff-chartapichanges.md`.

`GET /api/v1/dashboard/charts/{chart}` with optional `from_date` and `to_date`. Amounts are
decimal strings or null. Every response has `items`, whose fields are:

| Chart | Fields of an item | Also in the response |
| --- | --- | --- |
| `invoice-trend` | `period` (YYYY-MM), `customer_invoice_amount`, `supplier_invoice_amount`, `total_invoice_amount`, `invoice_count`, `missing_fx_rate_count` | `period`, `currency` |
| `outstanding-balances` | `category`, `amount_eur`, `invoice_count`, `missing_fx_rate_count` | `reporting_date`, `currency` |
| `overdue-ageing` | `age_bucket`, `customer_amount_eur`, `supplier_amount_eur`, `invoice_count`, `missing_fx_rate_count` | `reporting_date`, `currency` |
| `invoice-payment-status` | `status`, `invoice_count`, `invoice_amount_eur`, `missing_fx_rate_count` | `period`, `currency` |
| `top-customers`, `top-suppliers` (`limit` 1-100, default 10) | `partner_number`, `partner_name`, `invoice_count`, `total_invoiced_eur`, `paid_amount_eur`, `outstanding_amount_eur`, `missing_fx_rate_count` | `period`, `currency` |
| `bank-reconciliation` | `status`, `transaction_count`, `total_amount_eur`, `missing_fx_rate_count` | `period`, `currency`, `missing_fx_rate_count` |
| `import-results` | `source_file`, `records_read`, `records_loaded`, `records_inserted`, `records_updated`, `records_skipped`, `records_rejected`, `import_error_count`, `run_count`, `status`, `last_imported_at` | `period` |

Charts use the same sides as the KPIs, and credit notes are payable. `customer_*` fields
contain receivable documents and `supplier_*` fields payable ones, so label them
"Receivables" and "Payables". In `invoice-trend`, `total_invoice_amount` subtracts credit
notes like `total_invoiced_eur`, so it is not the sum of the other two. `top-customers`
does not contain credit notes. `invoice-payment-status` amounts are signed, and
`GET /dashboard/invoices/summary` still goes by invoice number (credit notes subtracted).

### GET /api/v1/invoices and GET /api/v1/bank-transactions

Query parameters: `page` (default 1), `count` (1-500, default 100), `date_from`,
`date_until` (inclusive; `invoice_date` or `booking_date`). Note the different names than
in the dashboard.

```json
{
  "items": [
    {
      "invoice_no": "RE-2026-00001",
      "partner_no": "K00001",
      "invoice_date": "2026-01-10",
      "due_date": "2026-02-09",
      "currency": "EUR",
      "direction": "receivable",
      "net_amount": "100.00",
      "vat_rate_pct": "19.00",
      "vat_amount": "19.00",
      "gross_amount": "119.00",
      "document_type": "Rechnung",
      "description": null,
      "status": "open",
      "offset_account_code": null,
      "source_file": "invoices.csv",
      "created_at": "2026-11-30T09:00:00Z",
      "updated_at": "2026-11-30T09:00:00Z"
    }
  ],
  "pagination": { "page": 1, "count": 100, "total": 1, "total_pages": 1 }
}
```

An item of `/bank-transactions`:

```json
{
  "id": 1,
  "external_tx_id": "TX-1",
  "booking_date": "2026-01-20",
  "value_date": null,
  "currency": "EUR",
  "amount": "119.00",
  "transaction_type": "credit",
  "counterparty_name": "Example GmbH",
  "counterparty_iban": "DE00****5678",
  "remittance_info": "Zahlung RE-2026-00001 danke",
  "document_references": ["RE-2026-00001"],
  "matched_invoice_no": null,
  "account_code": null,
  "reconciliation_status": "unmatched",
  "batch_id": "00000000-0000-0000-0000-000000000001",
  "source_file": "bank_transactions.json",
  "source_row": 1,
  "created_at": "2026-11-30T09:00:00Z",
  "updated_at": "2026-11-30T09:00:00Z"
}
```

### Errors

| Code | When | Body |
| --- | --- | --- |
| 404 | Unknown or removed path | `{"detail": "Not Found"}` |
| 422 | Invalid parameter, e.g. a date that is not `YYYY-MM-DD` | `{"detail": [{"type": "...", "loc": ["query", "from_date"], "msg": "...", "input": "..."}]}` |
| 422 | Reversed range (dashboard) | `{"detail": "from_date must not be after to_date"}` |
| 422 | Reversed range (lists) | `{"detail": "date_from must not be after date_until"}` |
| 500 | Unexpected error, e.g. a missing table or column | `{"detail": "Internal server error"}` |
| 503 | Database unreachable | `{"detail": "Service unavailable"}` |

`detail` of a 422 is a list or a string; handle both.

## 3. Fields, enums and validation rules

| Field | Values and rules |
| --- | --- |
| `invoices.direction` | `payable` if `document_type` is `Gutschrift` or the number starts with `ER-`, else `receivable`. **Not** customer or supplier: customer credit notes are payable |
| `invoices.net_amount`, `vat_amount`, `gross_amount` | >= 0. A negative `Rechnung` or mixed signs are rejected at import |
| `bank_transactions.transaction_type` | `credit` (money in) or `debit` (money out) |
| `bank_transactions.amount` | >= 0. Zero is rejected at import |
| `bank_transactions.document_references` | Invoice numbers found in `remittance_info`, possibly empty or several |
| `import_errors.error_code` for invoices | `DUPLICATE`, `Added Corrected Data`, `Added Latest Record`, `Invalid Data` (the message starts with the category if a row was invalid), `WARNING_...` |
| `transaction_status` | `completed`, `partially_completed`, `pending`, `overpaid`, `requires_review` |
| Bank reconciliation status | `matched`, `suggested`, `unmatched`, `manual_review` |
| Import status | `RUNNING`, `COMPLETED`, `COMPLETED_WITH_ERRORS`, `FAILED` |

KPI rules:

- **Exchange rate:** the latest on or before `invoice_date`. A payment in the invoice's
  currency uses the invoice's rate; another currency uses the rate at `booking_date`.
- **Payments** count whenever they were booked. A `credit` settles only receivable
  documents, a `debit` only payable ones.
- **Matching:** `matched_invoice_no` if the status is `matched`, else `document_references`
  if the status is `unmatched`. `suggested` and `manual_review` do not count.
- **Several references:** the payment counts only if the gross amounts add up to it
  exactly, in one currency. Each invoice gets its own amount.
- **Balances** ignore `from_date`. Without `to_date` they include invoices up to today.
- **Credit notes are payable only.** They never reduce receivables and stay in payables
  until a debit refunds them. Every document is on exactly one side.
  `total_invoiced_eur` still subtracts them.

## 4. Integration notes and open points

- **Deploy** in this order: run `backend/database/init.sql` (adds the new columns, safe to
  repeat), then rebuild the backend, then restart the frontend.
- **Frontend:** types, API layer, KPI cards, details and test data are adapted to the new
  `metrics`. The dashboard has seven KPI cards, including `total_receivables`.
- **TODO:** `unmatched_transactions`; authentication; `users.name` (always `Admin`).
- **Payments without a reference:** 120 imported payments are not matched, see
  `docs/TODO.md`. Outstanding amounts are too high by whatever they settle.
