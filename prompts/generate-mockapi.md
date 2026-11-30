> **Superseded on 30 November 2026.** The mock endpoints were removed. The eight charts exist
> only under `/api/v1/dashboard/charts/` and return database data. Names and response fields
> below still apply; everything about mock data does not.

# Task: Implement Finance Dashboard Chart APIs in FastAPI Using Mock Data

## 1. Objective

Implement eight REST API endpoints 

Do not recreate or restructure the existing project unnecessarily.

For this phase, all endpoints must return realistic, consistent mock data. Do not connect to PostgreSQL or execute SQL queries for these chart endpoints yet.

The purpose is to complete and validate the frontend/backend integration before implementing actual database queries.

All APIs must follow the agreed response contracts described below.

## 2. API base path

All endpoints must start with:

`/api/v1/dashboard/charts/`

Implement these eight endpoints:

1. `GET /api/v1/dashboard/charts/invoice-trend`
2. `GET /api/v1/dashboard/charts/outstanding-balances`
3. `GET /api/v1/dashboard/charts/overdue-ageing`
4. `GET /api/v1/dashboard/charts/invoice-payment-status`
5. `GET /api/v1/dashboard/charts/top-customers`
6. `GET /api/v1/dashboard/charts/top-suppliers`
7. `GET /api/v1/dashboard/charts/bank-reconciliation`
8. `GET /api/v1/dashboard/charts/import-results`

## 3. Project structure

First inspect the existing backend structure.

Follow the existing project conventions. If a charts module does not exist, create.


Avoid duplicating existing routers, schemas, or services.

Keep mock data separate from endpoint definitions so it can later be replaced with database service implementations without changing the API response contracts.

## 4. Common API requirements

All eight endpoints must support:

- `from_date`: optional date, format `YYYY-MM-DD`.
- `to_date`: optional date, format `YYYY-MM-DD`.

Example:

`GET /api/v1/dashboard/charts/invoice-trend?from_date=2026-01-01&to_date=2026-10-31`

Validation rules:

1. Both date parameters are optional.
2. If neither is supplied, use a sensible default mock reporting period.
3. If only `from_date` is supplied, filter from that date onward.
4. If only `to_date` is supplied, filter up to that date.
5. Both date boundaries are inclusive.
6. Return HTTP 422 when `from_date` is later than `to_date`.
7. Use `datetime.date` for date parameters.
8. Return dates in ISO 8601 format.
9. Return monetary values in EUR.
10. Use realistic and internally consistent mock data.

Use shared date validation logic rather than repeating validation code in every endpoint.

### Mock-data behavior

- Mock data must be deterministic.
- Do not generate random values on every API request.
- The same query parameters should return the same response.
- Use realistic German business names and accounting values.
- Generate enough historical mock data to test different date ranges.
- Use the selected date range to filter the relevant chart records.
- Return empty arrays when there is no data in the selected range.
- For summary charts with fixed categories, return all categories with zero values where appropriate.
- Never fabricate records outside the selected date range.

For endpoints based on financial position, use the reporting date (`to_date`, or a fixed mock current date when omitted). Include older unpaid invoices even if their invoice dates precede `from_date`.

Keep the mock dataset in one reusable service instead of defining separate unrelated data inside each endpoint.

## 5. API 1: Monthly invoice trend

### Endpoint

`GET /api/v1/dashboard/charts/invoice-trend`

### Chart type

Stacked bar chart / timeseries.

### Response schema

```json
{
  "period": {
    "from_date": "2026-01-01",
    "to_date": "2026-10-31"
  },
  "currency": "EUR",
  "items": [
    {
      "period": "2026-01",
      "customer_invoice_amount": 120000.00,
      "supplier_invoice_amount": 80000.00,
      "total_invoice_amount": 200000.00,
      "invoice_count": 45
    },
    {
      "period": "2026-02",
      "customer_invoice_amount": 145000.00,
      "supplier_invoice_amount": 95000.00,
      "total_invoice_amount": 240000.00,
      "invoice_count": 52
    }
  ]
}
```

### Requirements

- Generate mock invoice records with invoice dates.
- Group them by calendar month.
- Separate customer and supplier invoice amounts.
- Include invoice count.
- Apply credit-note sign conventions consistently.
- Return months in chronological order.
- Fill missing months with zero values where practical.

## 6. API 2: Outstanding balances

### Endpoint

`GET /api/v1/dashboard/charts/outstanding-balances`

### Chart type

Horizontal bar chart.

### Response schema

```json
{
  "reporting_date": "2026-10-31",
  "currency": "EUR",
  "items": [
    {
      "category": "Receivables",
      "amount_eur": 150000.00,
      "invoice_count": 42
    },
    {
      "category": "Payables",
      "amount_eur": 85000.00,
      "invoice_count": 31
    }
  ]
}
```

### Requirements

- Generate mock customer and supplier invoices.
- Include invoice gross amounts and payment amounts.
- Calculate outstanding amounts as gross amount minus confirmed payments.
- Calculate customer receivables and supplier payables separately.
- Include only invoices with outstanding balances.
- Use the reporting date to calculate the current position.
- Include invoices older than `from_date` when they remain unpaid.
- Do not include future invoices that have not yet been issued as of the reporting date.

## 7. API 3: Overdue invoice ageing

### Endpoint

`GET /api/v1/dashboard/charts/overdue-ageing`

### Chart type

Stacked bar chart.

### Response schema

```json
{
  "reporting_date": "2026-10-31",
  "currency": "EUR",
  "items": [
    {
      "age_bucket": "Not overdue",
      "customer_amount_eur": 45000.00,
      "supplier_amount_eur": 25000.00,
      "invoice_count": 18
    },
    {
      "age_bucket": "1-30 days",
      "customer_amount_eur": 15000.00,
      "supplier_amount_eur": 5000.00,
      "invoice_count": 12
    },
    {
      "age_bucket": "31-60 days",
      "customer_amount_eur": 8000.00,
      "supplier_amount_eur": 12000.00,
      "invoice_count": 9
    },
    {
      "age_bucket": "61-90 days",
      "customer_amount_eur": 3000.00,
      "supplier_amount_eur": 4000.00,
      "invoice_count": 5
    },
    {
      "age_bucket": "More than 90 days",
      "customer_amount_eur": 2000.00,
      "supplier_amount_eur": 6000.00,
      "invoice_count": 4
    }
  ]
}
```

### Requirements

- Generate mock invoices with different due dates.
- Include partially paid and unpaid invoices.
- Calculate outstanding amounts.
- Calculate overdue days relative to the reporting date.
- Group outstanding balances into the five specified buckets.
- Separate customer and supplier amounts.
- Exclude fully paid invoices.
- Return all five age buckets, including zero-value buckets.

## 8. API 4: Invoice payment status

### Endpoint

`GET /api/v1/dashboard/charts/invoice-payment-status`

### Chart type

Donut / pie chart.

### Response schema

```json
{
  "currency": "EUR",
  "items": [
    {
      "status": "completed",
      "invoice_count": 120,
      "invoice_amount_eur": 250000.00
    },
    {
      "status": "partially_completed",
      "invoice_count": 35,
      "invoice_amount_eur": 95000.00
    },
    {
      "status": "pending",
      "invoice_count": 60,
      "invoice_amount_eur": 145000.00
    },
    {
      "status": "overpaid",
      "invoice_count": 3,
      "invoice_amount_eur": 5000.00
    },
    {
      "status": "requires_review",
      "invoice_count": 4,
      "invoice_amount_eur": 12000.00
    }
  ]
}
```

### Requirements

Generate mock invoices with these statuses:

- `completed`
- `partially_completed`
- `pending`
- `overpaid`
- `requires_review`

Calculate status based on payment data where possible rather than assigning arbitrary status values.

Return all statuses, even when a status count is zero.

Use invoice date for date-range filtering.

## 9. API 5: Top customers

### Endpoint

`GET /api/v1/dashboard/charts/top-customers`

### Chart type

Horizontal bar chart.

### Additional query parameter

- `limit`: optional integer, default 10, minimum 1, maximum 100.

### Response schema

```json
{
  "currency": "EUR",
  "items": [
    {
      "partner_number": "K00001",
      "partner_name": "Müller Technik KG",
      "invoice_count": 25,
      "total_invoiced_eur": 250000.00,
      "paid_amount_eur": 200000.00,
      "outstanding_amount_eur": 50000.00
    },
    {
      "partner_number": "K00002",
      "partner_name": "Schmidt Industries",
      "invoice_count": 18,
      "total_invoiced_eur": 180000.00,
      "paid_amount_eur": 150000.00,
      "outstanding_amount_eur": 30000.00
    }
  ]
}
```

### Requirements

- Generate at least 15 customer records.
- Generate multiple invoices for each customer.
- Aggregate invoice values by customer.
- Rank by total invoiced EUR descending.
- Return only customer partners.
- Calculate paid and outstanding amounts as of the reporting date.
- Apply date range to invoice activity.
- Support the `limit` parameter.

## 10. API 6: Top suppliers

### Endpoint

`GET /api/v1/dashboard/charts/top-suppliers`

### Chart type

Horizontal bar chart.

### Additional query parameter

- `limit`: optional integer, default 10, minimum 1, maximum 100.

### Response schema

```json
{
  "currency": "EUR",
  "items": [
    {
      "partner_number": "S00001",
      "partner_name": "ABC Industrial Supplies",
      "invoice_count": 20,
      "total_invoiced_eur": 175000.00,
      "paid_amount_eur": 140000.00,
      "outstanding_amount_eur": 35000.00
    },
    {
      "partner_number": "S00002",
      "partner_name": "Global Components GmbH",
      "invoice_count": 15,
      "total_invoiced_eur": 120000.00,
      "paid_amount_eur": 100000.00,
      "outstanding_amount_eur": 20000.00
    }
  ]
}
```

### Requirements

- Generate at least 15 supplier records.
- Generate multiple invoices per supplier.
- Aggregate invoice values by supplier.
- Rank by total invoiced EUR descending.
- Return only supplier partners.
- Calculate paid and outstanding amounts as of the reporting date.
- Apply date range to invoice activity.
- Support the `limit` parameter.

## 11. API 7: Bank reconciliation status

### Endpoint

`GET /api/v1/dashboard/charts/bank-reconciliation`

### Chart type

Donut chart / stacked bar chart.

### Response schema

```json
{
  "period": {
    "from_date": "2026-01-01",
    "to_date": "2026-10-31"
  },
  "currency": "EUR",
  "items": [
    {
      "status": "matched",
      "transaction_count": 150,
      "total_amount_eur": 250000.00
    },
    {
      "status": "suggested",
      "transaction_count": 25,
      "total_amount_eur": 45000.00
    },
    {
      "status": "unmatched",
      "transaction_count": 40,
      "total_amount_eur": 75000.00
    },
    {
      "status": "manual_review",
      "transaction_count": 12,
      "total_amount_eur": 18000.00
    }
  ],
  "missing_fx_rate_count": 2
}
```

### Requirements

Generate mock bank transactions with:

- `matched`
- `suggested`
- `unmatched`
- `manual_review`

Each transaction should contain:
- External transaction ID
- Booking date
- Currency
- Original transaction amount
- EUR-converted amount
- Reconciliation status
- Optional matched invoice number

Rules:
- Filter using booking date.
- Group by reconciliation status.
- Convert all transaction amounts to EUR.
- Use historical booking-date FX rates for USD transactions.
- EUR transactions use rate 1.
- Matched transactions must have a valid invoice number.
- Transactions without an invoice number must not be counted as confirmed matches.
- Include missing FX rate count.
- Return all statuses even when counts are zero.

## 12. API 8: Import results

### Endpoint

`GET /api/v1/dashboard/charts/import-results`

### Chart type

Stacked bar chart.

### Response schema

```json
{
  "period": {
    "from_date": "2026-01-01",
    "to_date": "2026-10-31"
  },
  "items": [
    {
      "source_file": "invoices.csv",
      "records_read": 1000,
      "records_loaded": 980,
      "records_inserted": 800,
      "records_updated": 180,
      "records_skipped": 10,
      "records_rejected": 10,
      "import_error_count": 10,
      "status": "COMPLETED_WITH_ERRORS",
      "last_imported_at": "2026-10-31T14:30:00Z"
    },
    {
      "source_file": "partners.csv",
      "records_read": 500,
      "records_loaded": 500,
      "records_inserted": 500,
      "records_updated": 0,
      "records_skipped": 0,
      "records_rejected": 0,
      "import_error_count": 0,
      "status": "COMPLETED",
      "last_imported_at": "2026-10-30T12:15:00Z"
    }
  ]
}
```

### Requirements

Generate mock import history for:

- `partners.csv`
- `fx_rates.csv`
- `chart_of_accounts.csv`
- `invoices.csv`
- `bank_transactions.json`

Include realistic import statuses:
- `RUNNING`
- `COMPLETED`
- `COMPLETED_WITH_ERRORS`
- `FAILED`

Rules:
- Filter by import timestamps.
- Group by source file.
- Return the most recent import result for each source file.
- Include records read, loaded, inserted, updated, skipped, and rejected.
- Ensure counters are logically consistent.
- `import_error_count` must not duplicate `records_rejected`.
- Do not return confidential raw source records.

## 13. Pydantic response models

Create reusable Pydantic v2 models for all responses.

Requirements:
- Use `Decimal` for monetary amounts.
- Use `date` for date fields.
- Use `datetime` for timestamps.
- Use `Literal` or enums for fixed status values where appropriate.
- Use `list[...]` for chart items.
- Use `model_config` according to existing project conventions.
- Set `response_model` on every endpoint.
- Ensure the generated Swagger/OpenAPI documentation shows the response schemas correctly.

Do not return untyped dictionaries when a Pydantic response model is appropriate.

## 14. Mock service design

Implement one centralized mock service.

The service should maintain consistent related datasets:

- Mock partners
- Mock invoices
- Mock bank transactions
- Mock FX rates
- Mock import history
- Mock import errors

Use deterministic static data or a seeded generator.

Important:
- Bank transaction mock records should reference valid invoice numbers where marked as matched.
- Payment totals should reconcile with invoice paid amounts.
- Invoice payment statuses should be derived consistently.
- Customer and supplier records must have valid partner numbers.
- USD values should use historical mock FX rates.
- All timestamps and dates should be internally consistent.
- Reuse the same underlying mock dataset across all eight endpoints.

Do not generate independent random chart totals for each API. The endpoints should tell a consistent financial story.

## 15. Common response conventions

Use the response structures defined above.

Where applicable, include:

```json
{
  "period": {
    "from_date": "2026-01-01",
    "to_date": "2026-10-31"
  },
  "currency": "EUR",
  "items": []
}
```

For reporting-date-based endpoints, return `reporting_date` instead of misleadingly presenting the reporting date as an activity period.

Do not add unnecessary response wrappers if they are inconsistent with the existing API design.

## 16. Testing

Add tests using pytest and FastAPI TestClient.

Test all eight endpoints.

At minimum verify:

1. Every endpoint returns HTTP 200 for a valid date range.
2. Every endpoint returns the correct response structure.
3. Invalid date ranges return HTTP 422.
4. `from_date` filtering works.
5. `to_date` filtering works.
6. Date boundaries are inclusive.
7. No records are returned outside the selected activity date range.
8. Outstanding balances include older unpaid invoices.
9. Top customers contain only customer partners.
10. Top suppliers contain only supplier partners.
11. Top customer/supplier limit works.
12. Bank transaction statuses are grouped correctly.
13. Missing FX rates are visible.
14. Import result counters are consistent.
15. Empty date ranges return valid empty results or zero-valued fixed categories.
16. Mock data is deterministic across repeated requests.
17. Mock data relationships remain consistent across endpoints.

Use the existing test fixtures and application setup. Do not require a live PostgreSQL connection for these mock endpoints.

## 17. API documentation

Add clear endpoint descriptions and example responses to FastAPI Swagger documentation.

Document:
- Endpoint purpose
- Chart type
- Query parameters
- Response schema
- Date filtering behavior
- Currency convention
- Mock-data status

Make it explicit that these APIs currently return mock data and are not yet connected to PostgreSQL.

## 18. Future database integration

Structure the implementation so that replacing mock services with database-backed services is straightforward.

For example:

```text
api/dashboard.py
    -> chart_service.py
        -> chart_mock_service.py (current)
        -> chart_database_service.py (future)
```

Do not implement the database service now.

Do not change existing database models, initialization SQL, or reporting views.

Keep endpoint paths and response schemas stable so the React frontend does not need to change when mock data is replaced with actual database results.

## 19. Final deliverables

Provide:

1. Eight working FastAPI chart endpoints.
2. Centralized deterministic mock dataset.
3. Pydantic response schemas.
4. Shared date-range validation.
5. Registered charts router.
6. Pytest API tests.
7. Updated Swagger documentation.
8. A list of created and modified files.
9. Example curl commands for testing all eight endpoints.

Before finishing:

- Run `uv run pytest` from the backend directory.
- Verify application startup.
- Verify all eight endpoints appear in `/docs`.
- Test date filters with different ranges.
- Confirm the mock data is consistent between endpoints.
- Do not claim database integration because this task uses mock data only.

Keep the implementation simple, modular, and consistent with the existing FastAPI codebase. Avoid unnecessary abstractions and do not overengineer.