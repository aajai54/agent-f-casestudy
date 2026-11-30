/** List responses, following backend/openapi.json. Decimals are exact strings. */

export interface Pagination {
  page: number
  count: number
  total: number
  total_pages: number
}

export interface Page<T> {
  items: T[]
  pagination: Pagination
}

export interface ListQuery {
  page: number
  count: number
  /** YYYY-MM-DD, inclusive; empty for no limit. */
  from: string
  to: string
}

export type ListLoader<T> = (query: ListQuery, signal: AbortSignal) => Promise<Page<T>>

interface Lineage {
  batch_id: string | null
  source_file: string
  source_row: number
  created_at: string
  updated_at: string
}

export interface Partner extends Lineage {
  partner_no: string
  name: string
  partner_type: string
  country: string | null
  vat_id: string | null
  /** Masked by the backend. */
  iban: string | null
  email: string | null
  contact_person: string | null
  city: string | null
  created_date: string | null
}

export interface Invoice extends Omit<Lineage, 'batch_id' | 'source_row'> {
  invoice_no: string
  partner_no: string | null
  invoice_date: string
  due_date: string | null
  currency: string
  direction: 'receivable' | 'payable'
  net_amount: string
  vat_rate_pct: string
  vat_amount: string
  gross_amount: string
  document_type: string
  description: string | null
  status: string
  offset_account_code: string | null
}

export interface BankTransaction extends Lineage {
  id: number
  external_tx_id: string
  booking_date: string
  value_date: string | null
  currency: string
  /** Never negative, see transaction_type. */
  amount: string
  transaction_type: 'credit' | 'debit'
  counterparty_name: string | null
  /** Masked by the backend. */
  counterparty_iban: string | null
  remittance_info: string | null
  document_references: string[]
  matched_invoice_no: string | null
  account_code: string | null
  reconciliation_status: string
}

export interface FxRate extends Lineage {
  id: number
  rate_date: string
  currency: string
  rate: string
}

export interface ChartOfAccount extends Lineage {
  account_code: string
  name: string
  account_type: string
  is_active: boolean
}

export interface ImportRun {
  id: string
  batch_name: string
  source_file: string
  file_hash: string
  source_format: string
  status: string
  records_read: number
  records_loaded: number
  records_inserted: number
  records_updated: number
  records_skipped: number
  records_rejected: number
  records_flagged: number
  summary: string | null
  started_at: string
  completed_at: string | null
}

export interface ImportError {
  id: number
  batch_id: string
  source_file: string
  source_row: number | null
  business_key: string | null
  error_code: string
  error_message: string
  created_at: string
}
