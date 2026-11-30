# Frontend UX design

Status: **confirmed on 30 November 2026**: this layout, Modern Minimalist, bars for status
charts, and the `/api/v1/dashboard/charts/*` contract. The mockup `dashboard-mockup.html` shows the
layout only; it still has the colours of the earlier Ocean Depths proposal.

## Theme: Modern Minimalist

| Token | Value | Use |
| --- | --- | --- |
| Charcoal | `#36454f` | Header, main text, buttons, 9.9:1 on white |
| Slate Gray | `#708090` | Borders and icons, 4.05:1 on white |
| Muted ink | `#566472` | Secondary text, 6.07:1 on white |
| Light Gray | `#d3d3d3` | Dividers, text on charcoal at 6.6:1 |
| White | `#ffffff` | Cards; page background is `#f5f6f7` |

Font: DejaVu Sans, then Verdana and the system sans-serif. Spacing steps are 8 px.

Chart colours are assigned in a fixed order: customer invoices `#009494`, supplier invoices
`#c2611f`, credit notes `#3b62b5`, always with a legend. They replace the raw theme
swatches, which are too dark or too pale for charts. Every pair passes the
colour-blindness and contrast checks.

## Flow

1. Full-screen spinner while the user request runs (10 s timeout).
2. Failure: "No response from backend" and Retry. No other request is sent.
3. Success: layout appears and the dashboard requests start.
4. Changing a date reloads KPIs and charts. An invalid range shows an inline message
   and sends nothing. Reset restores the last six months.

## Dashboard

- Filter bar: From, To, Reset; last imported and last record on the right.
- Seven KPIs: total invoiced, total receivables, outstanding receivables, outstanding payables, overdue
  receivables, overdue payables, unmatched transactions (not available yet). No trend badges, because the
  API returns no comparison period.
- Four charts: invoice trend (credit notes below the axis), top customers, top suppliers,
  bank reconciliation. Status splits are bars, not donuts, so close values stay comparable.
- Two tables: overdue ageing (one row per unpaid document) and invoice payment status (one
  row per status and partner). Bars would have to add up money. Both scroll in their card.
- Dashboard Details: data quality, latest records, one reserved slot.
- Outstanding totals are KPIs only. Import runs and errors are on the History page.

## Data and History

Both pages use the same `DataTable`: pages and date filter run in the backend
(`page`, `count`, `date_from`, `date_until`). The API has no sorting or search, so the
table offers neither; doing it in the browser would only cover the visible page. The tab
is part of the URL. Amounts and rates are shown exactly as received, in their currency.

- Data: Partners, Invoices, Transactions, Forex Rate, Chart of Accounts.
- Import errors are marked Error, Warning, or Resolved (duplicate or corrected rows of
  one invoice, settled by a rule).
- History: Import History, Import Errors. "Show" in a run lists the errors of that run.

## States

| State | Behaviour |
| --- | --- |
| First load | Skeleton in each card |
| Date change | Previous result stays visible, dimmed, marked as busy |
| Empty | "No data in this period" in the card |
| Error | Message and Retry in the affected card only |
| Missing FX rates | "Partial total" and the number of records left out |
| Null amount | "Not available", never zero |

## Responsive and accessible

- From 1024 px: sidebar, 4 KPI columns, charts side by side.
- 640 to 1023 px: sidebar, 2 KPI columns, charts stacked.
- Below 640 px: navigation moves to the bottom edge, everything in one column.
- Target WCAG 2.1 AA: skip link, labelled inputs, visible focus, current page marked,
  keyboard access to every control, reduced motion, a table view for every chart.

## API mapping

Prefix `/api/v1`. KPIs and charts take `from_date` and `to_date`.

| UI | Endpoint | Backend |
| --- | --- | --- |
| Startup check | `/users/me` | exists |
| KPIs, metadata, details | `/dashboard/kpi` | exists |
| Data, History | `/partners`, `/invoices`, `/bank-transactions`, `/fx-rates`, `/chart-of-accounts`, `/import-history`, `/import-errors` | exists |
| Charts | `/dashboard/charts/` with `invoice-trend`, `overdue-ageing`, `invoice-payment-status`, `top-customers`, `top-suppliers`, `bank-reconciliation` | exists |

The contract is `prompts/handoff.md`, for charts `prompts/handoff-chartapichanges.md`. Every
chart but overdue ageing counts missing FX rates, there the amount is null; a KPI that needs a missing rate is null. Amounts stay as received in KPIs and tables; only bars and their
tooltips convert them to numbers. The frontend never adds or recalculates money.
