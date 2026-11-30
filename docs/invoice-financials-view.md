# Invoice financial reporting views

| File | Contents |
| --- | --- |
| `backend/database/init.sql` | `vw_invoice_payment_allocations`, `vw_unmatched_payments`, `vw_invoice_financials`, `vw_import_metrics` |
| `backend/database/dashboard_kpis.sql` | One example query per KPI |
| `backend/tests/integration/test_views.py` | Tests; see `backend/README.md` for how to run them |

All are normal views, so they always show current data and store nothing. They
read the source tables and never change them.

## Install

A new database volume gets the views automatically from `init.sql`. For an
existing database, run from the repository root (safe to repeat):

```bash
docker compose cp backend/database/init.sql db:/tmp/init.sql
docker compose exec db sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -f /tmp/init.sql'
```

`CREATE OR REPLACE VIEW` can add columns only at the end. To rename, remove or
reorder columns, drop the view first. A source column used by a view cannot change
its type until the view is dropped.

## Rules

Conventions marked (data) were confirmed with aggregate queries on the imported
export of 29 November 2026.

**Signs.** Stored amounts are never negative. Signed columns make credit notes negative.
A payment counts as negative if its `transaction_type` is `debit`. Payments take the
invoice's sign: receipts settle `RE-` invoices and outgoing payments settle `ER-`
invoices. The opposite direction is a refund: it settles a credit note or reverses a
payment. Customer and supplier come from the invoice number, not from
`invoices.direction`, which is `payable` for customer credit notes too.

**Payments** come from `vw_invoice_payment_allocations`, which is recalculated on every
query:

- `confirmed`: `reconciliation_status = 'matched'` with a `matched_invoice_no`.
- `reference`: an `unmatched` payment whose text names exactly one existing invoice and
  that moved in the expected direction. The whole payment counts. If the amount
  differs, `verified_status` is `amount_mismatch`.
- `split_reference`: the text names several invoices in the payment's currency whose
  amounts add up to the payment exactly. Each is settled in full.

Amounts or names alone never make a match. Invoice numbers must be written exactly. A
payment naming an unknown invoice is not matched at all.

**Exchange rates.** `rate` is foreign currency per 1 EUR, so `EUR = amount / rate`.
The latest rate on or before `invoice_date` or `booking_date` is used, because there
are no weekend rates (data). EUR uses 1. No rate gives NULL and `missing_rate`. There
is no age limit: check `fx_rate_date`.

**Balances.** If invoice and payments share a currency, the balance is calculated in
that currency and then converted at the invoice rate. A USD invoice paid in full in
USD is therefore settled, whatever the rate did. If currencies differ, both sides are
compared in EUR, and the original-currency paid and pending amounts are NULL.

**Rounding.** All amounts are `NUMERIC`. EUR values are rounded to cents per invoice
and per payment. Same-currency balances are exact to the cent; a difference of up to
0.01 EUR is accepted only when currencies differ.

## Status

The first matching rule applies.

| `transaction_status` | Rule |
| --- | --- |
| `requires_review` | Customer/supplier contradicts the invoice number, or a needed rate is missing |
| `completed` | Paid amount equals the invoice amount |
| `requires_review` | Currencies differ and the EUR amounts do not match; it may be an exchange difference |
| `pending` | Nothing paid, or fully reversed |
| `requires_review` | Money moved in the wrong direction |
| `partially_completed` | Less than the invoice amount |
| `overpaid` | More than the invoice amount |

## Columns that need explaining

| Column | Meaning |
| --- | --- |
| `gross_amount`, `gross_amount_eur` | As stored |
| `gross_amount_eur_signed` | Credit notes always negative. Use for totals |
| `paid_amount`, `paid_amount_eur` | In the invoice's sign: normally positive, negative for credit notes |
| `pending_amount` | Signed balance in invoice currency |
| `pending_amount_eur` | EUR gross minus EUR paid, each at its own date. Contains exchange differences |
| `pending_amount_eur_signed` | Balance without exchange differences. **Use for all balances** |
| `fx_difference_eur` | `pending_amount_eur - pending_amount_eur_signed` |
| `fx_status` | `not_required`, `available` or `missing_rate` (invoice or any payment) |
| `direction`, `balance_eur`, `is_outstanding` | Used by the charts: side of the document, its unpaid amount as a positive number (credit notes are payable), and whether it is above zero |
| `is_open` | Positive balance, also when only the rate is missing. Never true for unpaid credit notes |
| `is_overdue`, `days_overdue` | Open and due before `CURRENT_DATE` of the database session (UTC in Docker) |
| `has_currency_mismatch` | At least one payment is in another currency |
| `verified_status` | Invoice compared with its payments: `verified` (equal), `amount_mismatch`, `unverified` (no payment) or `requires_review`. The status in the invoice file is ignored |
| `match_methods` | How its payments were found: `confirmed`, `reference`, `split_reference` |
| `has_direction_conflict` | Partner is a supplier on an `RE-` or a customer on an `ER-` invoice |

`fx_rate_date`, `fx_difference_eur`, `has_currency_mismatch`, `has_direction_conflict`
and `match_methods` are additions to the original requirement.

## KPI definitions

These describe `dashboard_kpis.sql`. The API endpoint `/api/v1/dashboard/kpi` does not use
the views and has its own definitions, see `backend/queries/kpi_queries.py`.

- **Total invoiced** is `total_eur`, customer and supplier invoices together, with
  `total_customer` and `total_supplier` separately. The sum mixes revenue and cost.
- **Outstanding** includes unapplied credit notes and overpayments as negative
  amounts and all unpaid invoices up to the reporting date, however old.
- **Overdue** contains open invoices only. Credit notes do not reduce it.
- **Missing rates** are left out of a sum, so every EUR total has `without_rate`, the
  number of invoices left out. Show both.
- **Import errors** are distinct rejected rows plus failed runs. A retry of
  the same content replaces the rejections of earlier runs. File-level errors count through their
  failed run only, and warnings do not count. `unresolved_failed_imports` excludes
  failures followed by a successful import of the same file name.
- **Last imported**: `last_import_started_at` is any attempt,
  `last_import_completed_at` the last successful one.
- **Latest record**: the latest invoice and booking dates, the latest of these and
  the latest rate date (`latest_business_date`), and the time a record last changed.

## Limitations and recommended changes

| Limitation | Minimum change |
| --- | --- |
| 120 payments do not name an invoice exactly (data) and stay unmatched; 69 differ from the amount of their invoice | Review `vw_unmatched_payments`, see `TODO.md` |
| Matches are derived, so a decision against one cannot be stored | Set `reconciliation_status` to `manual_review` |
| A payment naming several invoices counts only if the amounts add up | Table for manual allocations |
| Credit notes cannot be applied to an invoice: they do not name one (data) | Nullable `invoices.corrects_invoice_no`, decided by finance |
| Twelve invoices appear twice in the file, once `open` and once `corrected`, with different amounts. The `corrected` row always wins, as decided on 30 November 2026. Payments equal its amount in all ten cases where one exists (data). Databases imported earlier hold the `open` row of six invoices | Run `export --file invoices.csv` again |
| Balances use all payments booked so far. A past reporting date changes only the due-date and invoice-date tests | SQL function taking a reporting date |
| Cash discount, bank fees and exchange results are not booked. 52 EUR payments are lower and 19 higher than the one invoice they name (data) | Table for manual allocations with a type |
| `import_errors` has no severity; warnings are recognized by the `WARNING_` prefix | Column `severity` |

No index was added. On the real data the aggregate over the view takes about 0.2 s,
because matches are derived from the payment texts on every query,
and `uq_fx_rates_date_currency` and `idx_fx_rates_currency_date` already cover the
rate lookup.
