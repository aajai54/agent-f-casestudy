import { useRangeApi } from '../../hooks/useRangeApi'
import * as api from '../../services/api'
import type { DateRange, MissingFxRates, Money } from '../../types/api'
import {
  formatCompactMoney,
  formatCount,
  formatDate,
  formatMoney,
  formatMonth,
  formatStatus,
  toChartNumber,
} from '../../utils/format'
import { ChartCard } from '../charts/ChartCard'
import { HorizontalBars } from '../charts/HorizontalBars'
import { CHART_COLORS } from '../charts/palette'
import { StackedColumns } from '../charts/StackedColumns'

interface Props {
  range: DateRange
}

const TREND_SERIES = [
  { key: 'customer', name: 'Customer invoices', color: CHART_COLORS.customer },
  { key: 'supplier', name: 'Supplier invoices', color: CHART_COLORS.supplier },
  // Below the axis, because they reduce the total.
  { key: 'creditNotes', name: 'Credit notes', color: CHART_COLORS.creditNotes, below: true },
]

/** An amount can be a partial total, or null if none of its records has a rate. */
function missingText(count: number, records: string) {
  return count > 0
    ? `Partial total: ${formatCount(count)} ${records} without an exchange rate left out.`
    : undefined
}

const missingRates = (items: MissingFxRates[], records: string) =>
  missingText(
    items.reduce((sum, item) => sum + item.missing_fx_rate_count, 0),
    records,
  )

const FULL = 'lg:col-span-6'
const HALF = 'lg:col-span-3'

function InvoiceTrend({ range }: Props) {
  return (
    <ChartCard
      title="Monthly invoice trend"
      subtitle="By invoice date, EUR. Total = customer + supplier - credit notes"
      className={FULL}
      state={useRangeApi(api.getInvoiceTrend, range)}
      isEmpty={({ items }) => items.every((item) => item.invoice_count === 0)}
      note={({ items }) => missingRates(items, 'invoices')}
      table={({ items }) => ({
        head: [
          'Month',
          'Customer invoices',
          'Supplier invoices',
          'Credit notes',
          'Total',
          'Invoices',
        ],
        rows: items.map((item) => [
          formatMonth(item.period),
          formatMoney(item.customer_invoice_amount),
          formatMoney(item.supplier_invoice_amount),
          formatMoney(item.credit_notes),
          formatMoney(item.total_invoice_amount),
          formatCount(item.invoice_count),
        ]),
      })}
    >
      {({ items }) => (
        <StackedColumns
          series={TREND_SERIES}
          formatAxis={formatCompactMoney}
          formatValue={formatMoney}
          rows={items.map((item) => ({
            label: formatMonth(item.period),
            customer: toChartNumber(item.customer_invoice_amount),
            supplier: toChartNumber(item.supplier_invoice_amount),
            creditNotes: toChartNumber(item.credit_notes),
          }))}
        />
      )}
    </ChartCard>
  )
}

/** The side that does not apply to a document is 0.00. Null is unknown, not zero. */
function formatSide(amount: Money | null) {
  return amount !== null && Number(amount) === 0 ? '–' : formatMoney(amount)
}

function OverdueAgeing({ range }: Props) {
  return (
    <ChartCard
      title="Overdue ageing"
      subtitle={({ items, reporting_date }) => {
        const overdue = items.filter((item) => item.days_overdue > 0).length
        return `As of ${formatDate(reporting_date)}, EUR. ${formatCount(items.length)} unpaid documents, ${formatCount(overdue)} overdue. Credit notes are payables`
      }}
      className={HALF}
      state={useRangeApi(api.getOverdueAgeing, range)}
      isEmpty={({ items }) => items.length === 0}
      table={({ items }) => ({
        head: ['Age', 'Invoice no', 'Partner name', 'Receivables', 'Payables'],
        textColumns: 3,
        keys: items.map((item) => item.invoice_no),
        rows: items.map((item) => [
          item.age,
          item.invoice_no,
          item.partner_name ?? '–',
          formatSide(item.receivables_eur),
          formatSide(item.payables_eur),
        ]),
      })}
    />
  )
}

function PaymentStatus({ range }: Props) {
  return (
    <ChartCard
      title="Invoice payment status"
      subtitle="Invoices issued in the period. Amount is the unpaid part, EUR"
      className={HALF}
      state={useRangeApi(api.getPaymentStatus, range)}
      isEmpty={({ items }) => items.length === 0}
      note={({ items }) => missingRates(items, 'invoices')}
      table={({ items }) => ({
        head: ['Status', 'Partner name', 'Invoices count', 'Amount'],
        textColumns: 2,
        keys: items.map(({ status, partner_number }) => `${status}|${partner_number ?? ''}`),
        rows: items.map((item) => [
          formatStatus(item.status),
          item.partner_name ?? '–',
          formatCount(item.invoice_count),
          formatMoney(item.amount_eur),
        ]),
      })}
    />
  )
}

function TopPartners({ range, kind }: Props & { kind: 'customer' | 'supplier' }) {
  const valueName = kind === 'customer' ? 'Sales' : 'Invoiced'
  const load = kind === 'customer' ? api.getTopCustomers : api.getTopSuppliers
  return (
    <ChartCard
      title={`Top ${kind}s`}
      subtitle={
        kind === 'customer'
          ? 'Sales in the period: invoices minus credit notes, EUR'
          : 'Supplier invoices in the period without credit notes, EUR'
      }
      className={HALF}
      state={useRangeApi(load, range)}
      isEmpty={({ items }) => items.length === 0}
      note={({ items }) => missingRates(items, 'invoices')}
      table={({ items }) => ({
        head: ['Partner', 'Number', 'Invoices', valueName, 'Paid', 'Outstanding'],
        rows: items.map((item) => [
          item.partner_name,
          item.partner_number,
          formatCount(item.invoice_count),
          formatMoney(item.total_invoiced_eur),
          formatMoney(item.paid_amount_eur),
          formatMoney(item.outstanding_amount_eur),
        ]),
      })}
    >
      {({ items }) => (
        <HorizontalBars
          valueName={valueName}
          formatValue={formatMoney}
          rows={items.map((item) => ({
            id: item.partner_number,
            name: item.partner_name,
            value: toChartNumber(item.total_invoiced_eur),
            text: formatCompactMoney(item.total_invoiced_eur),
            fill: CHART_COLORS[kind],
          }))}
        />
      )}
    </ChartCard>
  )
}

function BankReconciliation({ range }: Props) {
  return (
    <ChartCard
      title="Bank reconciliation"
      subtitle="By booking date. Matched: amount equals the invoice. Money in and out added up"
      className={FULL}
      state={useRangeApi(api.getBankReconciliation, range)}
      isEmpty={({ items }) => items.every((item) => item.transaction_count === 0)}
      note={({ missing_fx_rate_count: missing }) => missingText(missing, 'transactions')}
      table={({ items }) => ({
        head: ['Status', 'Transactions', 'Amount'],
        rows: items.map((item) => [
          formatStatus(item.status),
          formatCount(item.transaction_count),
          formatMoney(item.total_amount_eur),
        ]),
      })}
    >
      {({ items }) => (
        <HorizontalBars
          valueName="Transactions"
          formatValue={formatCount}
          rows={items.map((item) => ({
            id: item.status,
            name: formatStatus(item.status),
            value: item.transaction_count,
            text: `${formatCount(item.transaction_count)} · ${formatCompactMoney(item.total_amount_eur)}`,
            fill: CHART_COLORS.customer,
          }))}
        />
      )}
    </ChartCard>
  )
}

export function ChartGrid({ range }: Props) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-6">
      <InvoiceTrend range={range} />
      <OverdueAgeing range={range} />
      <PaymentStatus range={range} />
      <TopPartners range={range} kind="customer" />
      <TopPartners range={range} kind="supplier" />
      <BankReconciliation range={range} />
    </div>
  )
}
