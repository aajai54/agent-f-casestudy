# Handoff: chart API changes for the frontend

State: 30 November 2026, uncommitted. This replaces the "Charts" section of
`prompts/handoff.md`. All other sections there still apply.

Base path: `/api/v1/dashboard/charts`. URLs, method (`GET`), query parameters and errors
of the remaining endpoints are unchanged. There is no dummy data in any of them.

> **Deploy backend and frontend together.** `overdue-ageing` and `invoice-payment-status`
> have a new response, and two endpoints are gone. The current frontend breaks on them.

## 1. Overview

| Endpoint | Change | Frontend work |
| --- | --- | --- |
| `invoice-trend` | New field `credit_notes`; customer and supplier amounts without credit notes | Add the third series, rename labels |
| `overdue-ageing` | **Breaking:** one record per document instead of five buckets | Replace the chart with a table |
| `invoice-payment-status` | **Breaking:** one record per status and partner; only three statuses | Replace the chart with a table |
| `top-customers` | Amount is now invoices minus credit notes; same fields | Change the subtitle |
| `top-suppliers` | Supplier invoices only; same fields | Check the subtitle |
| `bank-reconciliation` | `matched` requires an equal amount; same fields | Change the subtitle, see section 4 |
| `outstanding-balances` | **Removed** (404). The KPIs contain this information | Remove the chart |
| `import-results` | **Removed** (404). `/import-history` and `/import-errors` are unchanged | Remove the chart |

## 2. Common rules

- **Query parameters:** `from_date`, `to_date` (`YYYY-MM-DD`, optional, inclusive).
  `top-*` also accept `limit` (1-100, default 10).
- **Amounts** are EUR as exact decimal strings (`"1234.50"`) or `null`. `null` means that
  an exchange rate is missing: show it as not available, never as 0.
- **Totals with `missing_fx_rate_count` > 0** leave those records out. Keep the existing
  "Partial total" note. `overdue-ageing` has no such count: there the amount is `null`.
- **Do not add up or recalculate money in the frontend.** Every total that is needed comes
  from an endpoint. Counting rows is fine.
- **Partner names are not unique.** Use `partner_number` in React keys. Both can be `null`
  (a document without a partner), so add the status or invoice number to the key.

## 3. Endpoints

### 3.1 invoice-trend

Response: `period`, `currency`, `items`.

```json
{
  "period": { "from_date": "2026-01-01", "to_date": "2026-03-31", "reporting_date": "2026-03-31" },
  "currency": "EUR",
  "items": [
    {
      "period": "2026-03",
      "customer_invoice_amount": "300.00",
      "supplier_invoice_amount": "80.00",
      "credit_notes": "30.00",
      "total_invoice_amount": "350.00",
      "invoice_count": 5,
      "missing_fx_rate_count": 0
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `customer_invoice_amount` | `RE-` invoices, **without** credit notes |
| `supplier_invoice_amount` | `ER-` invoices, **without** credit notes |
| `credit_notes` | All credit notes (`Gutschrift`), as a positive amount |
| `total_invoice_amount` | customer + supplier - credit notes. Sums up to the KPI `total_invoiced_eur` |
| `invoice_count` | Invoices and credit notes |

Every document is in exactly one of the three series. Months without documents are
returned with zeros.

**Frontend:**

- Three series: "Customer invoices", "Supplier invoices", "Credit notes". The labels
  "Receivables" and "Payables" are wrong here now, because credit notes are separate.
- Draw credit notes **below** the axis by negating the value for the bar only.
  `StackedColumns` already stacks by sign. Drawn upwards, the stack would be higher than
  the total.
- Show the positive amount as received in the table and the tooltip.
- Table columns: Month, Customer invoices, Supplier invoices, Credit notes, Total, Invoices.
- Subtitle, e.g. "By invoice date, EUR. Total = customer + supplier - credit notes".
- Add a third colour to `CHART_COLORS` and check its contrast like the other two.

### 3.2 overdue-ageing (breaking)

Response: `reporting_date`, `currency`, `items`. One item per document with an unpaid
balance, oldest due date first.

```json
{
  "reporting_date": "2026-03-31",
  "currency": "EUR",
  "items": [
    {
      "age": "More than 90 days",
      "days_overdue": 274,
      "due_date": "2025-06-30",
      "invoice_no": "RE-2025-00001",
      "partner_number": "K00001",
      "partner_name": "Example GmbH",
      "receivables_eur": "1000.00",
      "payables_eur": "0.00"
    }
  ]
}
```

| Requested column | Field | Type | Meaning |
| --- | --- | --- | --- |
| Age | `age` | string | `Not overdue`, `1-30 days`, `31-60 days`, `61-90 days`, `More than 90 days` |
| Invoice no | `invoice_no` | string | Unique, use it as the React key |
| Partner name | `partner_name` | string or null | |
| Receivables | `receivables_eur` | string or null | Unpaid balance of a customer invoice, else `"0.00"` |
| Payables | `payables_eur` | string or null | Unpaid balance of a supplier invoice or credit note, else `"0.00"` |
| (extra) | `days_overdue` | integer | 0 if not overdue or without due date |
| (extra) | `due_date` | date or null | |
| (extra) | `partner_number` | string or null | |

Removed fields: `age_bucket`, `customer_amount_eur`, `supplier_amount_eur`,
`invoice_count`, `missing_fx_rate_count`.

Business rules:

- Partial payments reduce the balance. Paid and overpaid documents are not returned.
- Payments count whenever they were booked, also after `to_date`.
- `from_date` has no effect. All documents issued up to `to_date` are included, however
  old. Without `to_date`, up to today.
- Credit notes are payable until refunded.
- Documents that are not due yet are included with `Not overdue`. Filter with
  `days_overdue > 0` to show overdue documents only.

**Frontend:**

- Replace `StackedColumns` with a table: Age, Invoice no, Partner name, Receivables,
  Payables. A bar chart would have to add up money.
- Empty state: `items.length === 0`.
- **The list is not paginated and can be long: 482 rows with the current data.** Use a
  scrollable area with a fixed height, or page through the rows in the browser.
- Show the side that does not apply as empty or "-". A document is on exactly one side:
  receivable if the number starts with `RE-` and `receivables_eur` is not `"0.00"`.
- `null` means unknown: show `NOT_AVAILABLE`.
- Keep the subtitle with `reporting_date`.

### 3.3 invoice-payment-status (breaking)

Response: `period`, `currency`, `items`. One item per status and partner.

```json
{
  "period": { "from_date": "2026-01-01", "to_date": "2026-03-31", "reporting_date": "2026-03-31" },
  "currency": "EUR",
  "items": [
    {
      "status": "partially_completed",
      "partner_number": "K00002",
      "partner_name": "Example GmbH",
      "invoice_count": 1,
      "amount_eur": "150.00",
      "missing_fx_rate_count": 0
    }
  ]
}
```

| Requested column | Field | Type | Meaning |
| --- | --- | --- | --- |
| Status | `status` | string | `pending`, `partially_completed`, `overpaid` |
| Partner name | `partner_name` | string or null | |
| Invoices count | `invoice_count` | integer | Documents of this partner with this status |
| Amount | `amount_eur` | string or null | **Unpaid part** of these documents. Negative if overpaid, or for open credit notes |
| (extra) | `partner_number` | string or null | |
| (extra) | `missing_fx_rate_count` | integer | |

Renamed and changed: `invoice_amount_eur` (gross value) to `amount_eur` (unpaid part). Statuses `completed` and `requires_review`
are no longer returned, and statuses without documents are missing instead of zero.

Business rules:

- The status is calculated from the matched payments of each document, not from the status
  in the invoice file.
- `invoice_date` is filtered by `from_date` and `to_date`.
- Order: status as listed above, then amount descending, then partner number.
- Without exchange differences: payments in the invoice's currency are deducted in that
  currency, then converted at the invoice's rate.
- Negative amounts are normal: `overpaid` shows the overpayment as a negative amount, and
  open credit notes are negative. Do not hide the sign. An overpaid credit note is
  positive.

**Frontend:**

- Replace `HorizontalBars` with a table: Status, Partner name, Invoices count, Amount.
  202 rows with the current data for the whole year, so make it scrollable.
- React key: `` `${status}|${partner_number ?? ''}` ``.
- Empty state: `items.length === 0`.
- Reduce the type `PaymentStatus` to the three statuses.
- Subtitle, e.g. "Invoices issued in the period. Amount is the unpaid part, EUR".

### 3.4 top-customers

Fields unchanged: `partner_number`, `partner_name`, `invoice_count`, `total_invoiced_eur`,
`paid_amount_eur`, `outstanding_amount_eur`, `missing_fx_rate_count`.

- `total_invoiced_eur` = customer invoices - credit notes in the period.
- `invoice_count` counts both.
- `paid_amount_eur` and `outstanding_amount_eur` are net as well. Refunds reduce the paid
  amount, open credit notes reduce the outstanding amount.
- A partner with only credit notes is returned with a negative amount. `HorizontalBars`
  must handle negative values.

**Frontend:** the subtitle "Total invoiced in the period without credit notes" is wrong
now. Use, e.g., "Sales in the period: invoices minus credit notes, EUR". Column "Invoiced"
becomes "Sales".

### 3.5 top-suppliers

Fields unchanged. Contains supplier invoices (`ER-`) only; supplier credit notes are
neither added nor subtracted. No change is needed in the frontend.

### 3.6 Removed: outstanding-balances and import-results

Both return 404 `{"detail": "Not Found"}`.

- Use the KPIs `outstanding_receivables_eur` and `outstanding_payables_eur`. They also
  deduct overpayments, which the chart did not.
- Import runs and errors stay on the History page, from `/import-history` and
  `/import-errors`.

## 4. Bank reconciliation

Fields unchanged. Decided on 30 November 2026: **`matched` requires an equal amount.**

| `status` | Meaning |
| --- | --- |
| `matched` | All payments of the invoice together equal its amount. Partial payments that add up are matched. With several invoices, every one must be equal |
| `manual_review` | An invoice was found, but its payments differ from its amount (partial, overpaid or another currency). Also if the match was confirmed. Plus payments marked as `manual_review` |
| `suggested` | Marked as `suggested` |
| `unmatched` | No usable invoice |

- Payments outside the date range count for the equality, so the status of a payment does
  not depend on the range.
- Balances, KPIs and `overdue-ageing` still deduct partial payments.
- Subtitle, e.g. "By booking date. Matched: amount equals the invoice. Money in and out
  added up".

These rules are still not defined:

| Open question | Why it matters |
| --- | --- |
| How is a payment in `manual_review` resolved, e.g. cash discount or bank fees? | 69 payments differ from the invoice amount, and even a confirmed match stays in `manual_review`. They are listed in `vw_unmatched_payments` (no API yet) |
| Who sets `suggested`, `manual_review` and a confirmed match, and where? | There is no screen or API for it. No payment has one of these marks |
| How are payments without an exact invoice number assigned? | 120 of 1362 payments, see `docs/TODO.md` |
| Which account does a bank transaction belong to? | `account_code` is never filled |
| Should money in and out be separate? | `total_amount_eur` adds both without signs |
| Which opening and closing balance applies? | The export contains none, so the bank account cannot be proven to balance |

Depends on these decisions: the KPI `unmatched_transactions`, which is still a
placeholder (always 0).

## 5. Checklist for the frontend

`src/types/api.ts`

- [ ] `InvoiceTrendItem`: add `credit_notes: Money | null`, correct the three comments.
- [ ] `OverdueAgeingItem`: replace by the fields in 3.2, without `MissingFxRates`.
- [ ] `PaymentStatus`: only `pending`, `partially_completed`, `overpaid`.
- [ ] `PaymentStatusItem`: replace by the fields in 3.3.
- [ ] Remove `OutstandingBalanceItem` and `ImportResultItem`. Keep `ImportStatus` if the
      History page uses it.

`src/services/api.ts`

- [ ] Remove `getOutstandingBalances` and `getImportResults` and their imports.

`src/components/dashboard/ChartGrid.tsx`

- [ ] `InvoiceTrend`: three series, table columns, subtitle.
- [ ] `OverdueAgeing`, `PaymentStatus`: table instead of chart.
- [ ] `TopPartners`: subtitle and column for customers.
- [ ] `BankReconciliation`: subtitle.
- [ ] Remove `OutstandingBalances`, `ImportResults` and `IMPORT_SERIES`.
- [ ] Layout: `InvoiceTrend` can take the full width (`lg:col-span-6`).

`src/components/charts/`

- [ ] `palette.ts`: colour for credit notes; remove the import colours if unused.
- [ ] `ChartCard`: an option to always show the table, without the Chart/Table switch.
- [ ] `HorizontalBars`: check negative values.

Tests and documents

- [ ] `src/test/backend.ts`: new test data, without the two removed endpoints.
- [ ] `DashboardPage.test.tsx`: six sections instead of eight; number of requests 1 + 6.
- [ ] New tests: `null` amounts, a partner that is `null`, two partners with the same name,
      a negative amount, credit notes below the axis, an empty list.
- [ ] `docs/design/frontend-ux-design.md`: list of charts and colours.

## 6. Backend reference

| File | Content |
| --- | --- |
| `backend/api/dashboard.py` | Routes |
| `backend/api/dashboard_queries.py` | Queries on `vw_invoice_financials` |
| `backend/schemas/dashboard.py` | Response schemas |
| `backend/tests/integration/test_dashboard.py` | Tests with examples of every rule |

No database change. Rebuild with `docker compose up -d --build --wait db backend`.
