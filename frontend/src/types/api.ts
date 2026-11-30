/** KPIs send JSON numbers, charts exact decimal strings. */
export type Money = string | number

export interface DateRange {
  from: string
  to: string
}

export interface User {
  name: string
  email: string
}

export interface KpiMetrics {
  total_invoices: number
  /** Amounts are null if a needed exchange rate is missing. */
  total_invoiced_eur: Money | null
  /** Customer invoices, without credit notes. */
  total_receivables: Money | null
  outstanding_receivables_eur: Money | null
  outstanding_payables_eur: Money | null
  overdue_receivables_eur: Money | null
  overdue_payables_eur: Money | null
  /** Placeholder, always 0: not calculated by the backend yet. */
  unmatched_transactions: number
  /** Of all imports, whatever the range. */
  import_errors: number
  last_imported_at: string | null
  /** Latest invoice date in the range. */
  latest_record_at: string | null
}

export interface DashboardSummary {
  period: {
    from_date: string | null
    to_date: string | null
    reporting_date: string
  }
  currency: string
  metrics: KpiMetrics
}

export interface ChartResponse<T> {
  items: T[]
}

export interface PeriodChartResponse<T> extends ChartResponse<T> {
  period: {
    from_date: string | null
    to_date: string | null
    reporting_date: string
  }
}

/** Records left out of the amounts of an item. */
export interface MissingFxRates {
  missing_fx_rate_count: number
}

export interface PositionChartResponse<T> extends ChartResponse<T> {
  reporting_date: string
  currency: string
}

export interface InvoiceTrendItem extends MissingFxRates {
  period: string
  /** Customer invoices, without credit notes. */
  customer_invoice_amount: Money | null
  /** Supplier invoices, without credit notes. */
  supplier_invoice_amount: Money | null
  /** All credit notes, as a positive amount. */
  credit_notes: Money | null
  /** Customer + supplier - credit notes. */
  total_invoice_amount: Money | null
  invoice_count: number
}

/** A document with an unpaid balance. It is on one side, the other one is 0.00. */
export interface OverdueAgeingItem {
  age: string
  days_overdue: number
  due_date: string | null
  invoice_no: string
  partner_number: string | null
  partner_name: string | null
  /** Null if the exchange rate is missing. */
  receivables_eur: Money | null
  payables_eur: Money | null
}

export type PaymentStatus = 'pending' | 'partially_completed' | 'overpaid'

/** The documents of one partner with one status. */
export interface PaymentStatusItem extends MissingFxRates {
  status: PaymentStatus
  partner_number: string | null
  partner_name: string | null
  invoice_count: number
  /** Unpaid part. Negative if overpaid, or for open credit notes. */
  amount_eur: Money | null
}

export interface TopPartnerItem extends MissingFxRates {
  partner_number: string
  partner_name: string
  invoice_count: number
  total_invoiced_eur: Money | null
  paid_amount_eur: Money | null
  outstanding_amount_eur: Money | null
}

export type ReconciliationStatus =
  | 'matched'
  | 'suggested'
  | 'unmatched'
  | 'manual_review'

export interface ReconciliationItem extends MissingFxRates {
  status: ReconciliationStatus
  transaction_count: number
  total_amount_eur: Money | null
}

export interface BankReconciliation
  extends PeriodChartResponse<ReconciliationItem> {
  currency: string
  missing_fx_rate_count: number
}
