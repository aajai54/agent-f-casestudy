# Task: Create a Unified Invoice Financial Reporting View in PostgreSQL

Implement a single PostgreSQL view named `vw_invoice_financials` that consolidates invoice, partner, bank transaction, and foreign exchange rate information. This view will serve as the primary data source for the finance dashboard and its KPIs.

Before implementing, inspect the existing database schema, initialization SQL, SQLAlchemy models, and project conventions. Reuse the actual table and column names from the existing schema. Do not introduce assumptions about columns that do not exist.

## 1. Source tables

Use the following existing tables:

- `invoices`
- `partners`
- `bank_transactions`
- `fx_rates`
- `import_history`
- `import_errors`

Use the existing foreign keys and relationships.

## 2. View granularity

The view must return exactly **one row per invoice**.

Important:
- An invoice can have multiple bank transactions.
- Aggregate bank transactions by invoice before joining them to invoices.
- Never directly join raw invoices to raw bank transactions and aggregate afterward, because this can duplicate invoice amounts.
- Include invoices that have no matching bank transactions.
- Include both customer and supplier invoices.
- Preserve credit notes and their document types.

## 3. Required invoice columns

Include these columns in the view:

| Column | Description |
|---|---|
| `invoice_number` | Invoice number |
| `invoice_date` | Invoice issue date |
| `due_date` | Invoice due date |
| `invoice_type` | Invoice document type, e.g. Rechnung or Gutschrift |
| `partner_number` | Partner number |
| `partner_name` | Partner name |
| `partner_type` | Customer or supplier |
| `currency` | Original invoice currency |
| `gross_amount` | Original gross invoice amount |
| `gross_amount_eur` | Gross invoice amount converted to EUR |
| `paid_amount` | Total confirmed payment amount in original currency, where meaningful |
| `paid_amount_eur` | Total confirmed payment amount converted to EUR |
| `pending_amount` | Outstanding invoice balance in original currency |
| `pending_amount_eur` | Outstanding invoice balance converted to EUR |
| `transaction_status` | Payment completion status |
| `transaction_count` | Number of confirmed matched bank transactions |
| `latest_transaction_date` | Latest confirmed matched transaction date |
| `fx_rate` | Exchange rate used for EUR conversion |
| `fx_status` | Whether the required exchange rate is available |
| `invoice_status` | Original invoice status |
| `batch_id` | Source import batch |
| `source_file` | Original source filename |
| `source_row` | Original source row number |
| `created_at` | Record creation timestamp |
| `updated_at` | Last record update timestamp |


## 4. Payment calculation and matching rules

Use `bank_transactions.matched_invoice_no` to identify confirmed invoice matches.

Only transactions with `reconciliation_status = 'matched'` should contribute to the confirmed paid amount.

Do not count transactions with `unmatched`, `suggested`, or `manual_review` status as confirmed payments.

Aggregate confirmed matched transactions per invoice.

Calculate:

- `paid_amount` = sum of confirmed matched transaction amounts, adjusted for the applicable currency and sign convention.
- `paid_amount_eur` = sum of confirmed matched transaction amounts converted individually to EUR using the transaction booking date.
- `pending_amount` = invoice gross amount minus confirmed paid amount, subject to consistent currency and sign handling.
- `pending_amount_eur` = invoice gross amount in EUR minus confirmed paid amount in EUR.

Do not subtract amounts in different currencies.

If a bank transaction currency differs from the invoice currency, convert both amounts to EUR before calculating the EUR outstanding balance. Do not present a misleading original-currency paid or pending amount when the currencies differ. In that case, return NULL for the original-currency calculation or clearly document the conversion policy.

### Transaction status

Derive `transaction_status` using the calculated outstanding balance:

- `completed`: confirmed payments cover the invoice amount.
- `partially_completed`: confirmed payments are greater than zero but less than the invoice amount.
- `pending`: no confirmed payment exists.
- `overpaid`: confirmed payments exceed the invoice amount, if applicable.
- `requires_review`: payment data cannot be reliably reconciled due to missing FX rates, currency mismatches, or invalid payment data.

Use a small monetary tolerance to avoid floating-point comparison problems. Use PostgreSQL NUMERIC calculations, not floating-point types.

**Important:** Do not assume every bank transaction is a positive payment. Inspect the sign conventions in the source data. Account for refunds, reversals, credit notes, and supplier/customer payment direction. Document the chosen convention.

## 5. Foreign exchange conversion

Use the existing `fx_rates` table.

The existing exchange rate convention is:

`rate` = units of foreign currency per 1 EUR.

Example:
- Currency: USD
- Rate: 1.0889
- USD amount: 1,088.90
- EUR amount: 1,000.00

Therefore:

`amount_eur = amount / rate`

Rules:
- EUR transactions use an exchange rate of 1.
- Invoice amounts must use the historical rate applicable on `invoice_date`.
- Bank transactions must use the historical rate applicable on `booking_date`.
- Prefer the latest available rate on or before the relevant transaction date.
- Never use today's exchange rate for historical transactions.
- If no applicable rate exists, return NULL for the converted amount and expose `missing_rate` in `fx_status`.
- Do not silently substitute zero for missing exchange rates.

If the finance team has specified an exact-date-only policy, use that instead of the latest-rate-on-or-before-date policy. Otherwise, implement the latter and document it.

## 6. Additional columns required for dashboard calculations

Include the following calculated columns:

| Column | Purpose |
|---|---|
| `is_customer_invoice` | Identifies customer invoices |
| `is_supplier_invoice` | Identifies supplier invoices |
| `is_credit_note` | Identifies credit notes |
| `is_open` | Identifies invoices with a positive outstanding balance |
| `is_overdue` | Outstanding balance exists and due date is before the reporting date |
| `days_overdue` | Number of days overdue |
| `is_fully_paid` | Identifies fully settled invoices |
| `is_partially_paid` | Identifies partially settled invoices |
| `is_missing_fx_rate` | Identifies invoices or associated transactions with missing FX rates |
| `invoice_count` | Constant 1 per invoice for aggregation |
| `gross_amount_eur_signed` | EUR gross amount normalized according to the agreed credit-note sign convention |
| `pending_amount_eur_signed` | EUR outstanding amount normalized according to the agreed credit-note sign convention |

For overdue calculations, use a reporting-date parameter in the dashboard query (normally `CURRENT_DATE` for the live dashboard). A PostgreSQL view cannot accept parameters directly, so expose `due_date` and `pending_amount_eur_signed` in the view and calculate overdue status in the dashboard query, or use `CURRENT_DATE` in the view with the limitation documented.

Do not treat a fully paid invoice as overdue even if its due date has passed.

## 7. Dashboard KPIs supported by the view

The view must support the following metrics for a selected date range:

1. **Total invoiced**  
   Sum of signed gross invoice amounts converted to EUR.

2. **Outstanding receivables**  
   Sum of outstanding EUR balances for customer invoices.

3. **Outstanding payables**  
   Sum of outstanding EUR balances for supplier invoices.

4. **Overdue receivables**  
   Sum of outstanding EUR balances for customer invoices whose due date is before the reporting date.

5. **Overdue payables**  
   Sum of outstanding EUR balances for supplier invoices whose due date is before the reporting date.

6. **Total invoices**  
   Count of invoices and credit notes.

7. **Unmatched transactions**  
   Count of bank transactions without a confirmed invoice match. Calculate this directly from `bank_transactions`, not by counting rows in the invoice view.

8. **Import errors**  
   Count of rejected or failed source records. Use the actual import error and import history status fields. Avoid counting the same failure twice if it is represented in both tables.

9. **Last imported**  
   Latest completed or attempted import timestamp, clearly defining whether this means latest started or completed import. Prefer exposing both `last_import_started_at` and `last_import_completed_at` in the dashboard aggregation if useful.

10. **Latest record**  
    Latest business record date or timestamp across the imported datasets. Define the meaning clearly. Prefer exposing the latest invoice date and latest bank transaction booking date separately, with an overall latest source record timestamp where reliable.

### Date-range rules

Do not blindly apply the same date column to every metric.

Use:
- `invoice_date` for invoice value and invoice count.
- `due_date` and the selected reporting date for overdue balances.
- `booking_date` for bank transaction metrics.
- `import_history.started_at` or `completed_at` for import metrics.
- The selected date range should be inclusive of both start and end dates.

Outstanding balances should represent the outstanding position as of the reporting date. Clearly distinguish this from invoices issued within the selected period. Do not accidentally exclude older unpaid invoices from outstanding balance calculations merely because their invoice date is before the selected start date.

## 8. Important data integrity limitations

Inspect the existing schema and identify any limitations before implementing the view.

In particular:
- `bank_transactions.matched_invoice_no` supports associating a transaction with one invoice, but does not support splitting one payment across multiple invoices.
- Multiple transactions may match one invoice.
- If partial payment allocations, split payments, or many-to-many matching are required, recommend a separate `invoice_payment_allocations` table.
- Do not invent allocations or infer payment matches based only on amount, name, or remittance text.
- A transaction marked `matched` but missing `matched_invoice_no` must not count as a confirmed invoice payment.
- Missing FX rates must be visible and must not silently distort KPI totals.
- Handle credit notes consistently. Document whether credit note amounts are stored as negative values or positive values with a document type indicating reversal. Normalize them once, not repeatedly in dashboard queries.

If the current schema cannot reliably calculate a metric, explain the limitation and recommend the minimum schema change required rather than returning misleading numbers.

## 9. Import metrics

The invoice reporting view should not be used to calculate import errors or import timestamps.

Create a separate dashboard aggregation query or SQL view using:
- `import_history`
- `import_errors`
- `bank_transactions`

Avoid duplicating import errors when joining batch-level and row-level records.

## 10. Implementation requirements

1. Inspect the existing PostgreSQL DDL and SQLAlchemy models.
2. Create the SQL view in a separate migration or reporting SQL file, following the existing project structure.
3. Use `CREATE OR REPLACE VIEW`.
4. Ensure the view is created in the configured PostgreSQL schema, not accidentally in `public`.
5. Use schema-qualified table references or the configured `search_path` consistently.
6. Use readable CTEs to separate:
   - invoice base data
   - invoice FX lookup
   - transaction FX lookup
   - confirmed transaction aggregation
   - final invoice calculations
7. Use `NUMERIC` for financial calculations and appropriate rounding to two decimal places for EUR amounts.
8. Add comments explaining the FX convention, payment rules, and credit-note sign convention.
9. Do not modify the source invoice or bank transaction data just to support reporting.
10. Do not introduce materialized views at this stage. Use a normal PostgreSQL view so results reflect current source data.
11. Add indexes only if justified by query plans and the existing schema. Do not add redundant indexes.
12. Ensure the view is compatible with the current PostgreSQL version and configured schema.

## 11. Validation and tests

Add SQL validation queries or automated tests covering:

- Invoice with no matched transaction → `pending`.
- Invoice with one full matched payment → `completed`.
- Invoice with multiple partial payments → `partially_completed` or `completed` when fully settled.
- Invoice with overpayment → `overpaid`.
- Unmatched or suggested transaction → does not increase paid amount.
- Matched transaction without invoice number → does not increase paid amount.
- Multiple bank transactions against one invoice → invoice appears only once.
- EUR invoice → no FX lookup required.
- USD invoice → historical invoice-date FX rate used.
- USD bank transaction → historical booking-date FX rate used.
- Missing FX rate → converted amount is NULL and missing-rate status is visible.
- Customer invoice and supplier invoice → correctly classified.
- Credit note → sign convention is applied consistently.
- Fully paid overdue invoice → not counted as overdue.
- Older unpaid invoice → included in current outstanding balances.
- Date-range filtering → correct for invoice and transaction dates.
- Dashboard totals → not duplicated by joins.

## 12. Deliverables

Provide:
1. SQL file creating `vw_invoice_financials`.
2. Any separate SQL required for dashboard-level import metrics.
3. Example SQL queries for all 10 dashboard KPIs.
4. A brief explanation of the view's columns and calculation rules.
5. Tests or reproducible validation SQL.
6. A list of schema limitations and any recommended changes.

Before finishing, run the available tests and validate the SQL against the existing schema where possible. Do not claim successful database execution if no database connection is available.