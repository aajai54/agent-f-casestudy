import type {
  BankTransaction,
  ChartOfAccount,
  FxRate,
  ImportError,
  ImportRun,
  Invoice,
  Partner,
} from '../../types/records'
import {
  formatAmount,
  formatCount,
  formatDate,
  formatStatus,
  formatTimestamp,
} from '../../utils/format'
import { ImportStatusBadge, SeverityBadge } from '../ui/StatusBadge'
import type { Column } from './DataTable'

const date = (value: string | null) => (value ? formatDate(value) : null)

const source: Column<{ source_file: string; source_row: number | null }> = {
  header: 'Source',
  cell: ({ source_file, source_row }) =>
    source_row === null ? source_file : `${source_file}, row ${source_row}`,
}

const currency: Column<{ currency: string }> = {
  header: 'Currency',
  cell: (row) => row.currency,
}

export const PARTNER_COLUMNS: Column<Partner>[] = [
  { header: 'Partner no.', cell: (row) => row.partner_no },
  { header: 'Name', cell: (row) => row.name },
  { header: 'Type', cell: (row) => formatStatus(row.partner_type) },
  { header: 'City', cell: (row) => row.city },
  { header: 'Country', cell: (row) => row.country },
  { header: 'VAT ID', cell: (row) => row.vat_id },
  { header: 'IBAN', cell: (row) => row.iban },
  { header: 'Contact', cell: (row) => row.contact_person },
  { header: 'Email', cell: (row) => row.email },
  { header: 'Created', cell: (row) => date(row.created_date) },
  source,
]

export const INVOICE_COLUMNS: Column<Invoice>[] = [
  { header: 'Invoice no.', cell: (row) => row.invoice_no },
  { header: 'Type', cell: (row) => row.document_type },
  { header: 'Direction', cell: (row) => formatStatus(row.direction) },
  { header: 'Partner no.', cell: (row) => row.partner_no },
  { header: 'Invoice date', cell: (row) => date(row.invoice_date) },
  { header: 'Due date', cell: (row) => date(row.due_date) },
  { header: 'Status', cell: (row) => formatStatus(row.status) },
  currency,
  { header: 'Net', align: 'right', cell: (row) => formatAmount(row.net_amount) },
  { header: 'VAT %', align: 'right', cell: (row) => row.vat_rate_pct },
  { header: 'VAT', align: 'right', cell: (row) => formatAmount(row.vat_amount) },
  { header: 'Gross', align: 'right', cell: (row) => formatAmount(row.gross_amount) },
  { header: 'Account', cell: (row) => row.offset_account_code },
  { header: 'Description', wide: true, cell: (row) => row.description },
  { header: 'Source', cell: (row) => row.source_file },
]

export const TRANSACTION_COLUMNS: Column<BankTransaction>[] = [
  { header: 'Transaction ID', cell: (row) => row.external_tx_id },
  { header: 'Booking date', cell: (row) => date(row.booking_date) },
  { header: 'Value date', cell: (row) => date(row.value_date) },
  currency,
  { header: 'Type', cell: (row) => formatStatus(row.transaction_type) },
  { header: 'Amount', align: 'right', cell: (row) => formatAmount(row.amount) },
  { header: 'Counterparty', cell: (row) => row.counterparty_name },
  { header: 'IBAN', cell: (row) => row.counterparty_iban },
  { header: 'Status', cell: (row) => formatStatus(row.reconciliation_status) },
  { header: 'Invoice no.', cell: (row) => row.matched_invoice_no },
  { header: 'Account', cell: (row) => row.account_code },
  { header: 'References', cell: (row) => row.document_references.join(', ') || null },
  { header: 'Remittance info', wide: true, cell: (row) => row.remittance_info },
  source,
]

export const FX_RATE_COLUMNS: Column<FxRate>[] = [
  { header: 'Date', cell: (row) => date(row.rate_date) },
  currency,
  // Shown as received, because every digit of a rate matters.
  { header: 'Rate per 1 EUR', align: 'right', cell: (row) => row.rate },
  source,
]

export const ACCOUNT_COLUMNS: Column<ChartOfAccount>[] = [
  { header: 'Account', cell: (row) => row.account_code },
  { header: 'Name', cell: (row) => row.name },
  { header: 'Type', cell: (row) => formatStatus(row.account_type) },
  { header: 'Active', cell: (row) => (row.is_active ? 'Yes' : 'No') },
  { header: 'Imported', cell: (row) => formatTimestamp(row.created_at) },
  source,
]

const RUN_COUNTS = [
  'read',
  'loaded',
  'inserted',
  'updated',
  'skipped',
  'rejected',
  'flagged',
] as const

export const importRunColumns = (
  onShowErrors: (run: ImportRun) => void,
): Column<ImportRun>[] => [
  { header: 'Started', cell: (row) => formatTimestamp(row.started_at) },
  {
    header: 'Completed',
    cell: (row) => (row.completed_at ? formatTimestamp(row.completed_at) : null),
  },
  { header: 'File', cell: (row) => row.source_file },
  { header: 'Status', cell: (row) => <ImportStatusBadge status={row.status} /> },
  ...RUN_COUNTS.map(
    (name): Column<ImportRun> => ({
      header: formatStatus(name),
      align: 'right',
      cell: (row) => formatCount(row[`records_${name}`]),
    }),
  ),
  {
    header: 'Errors',
    cell: (row) => (
      <button
        type="button"
        aria-label={`Show errors of ${row.batch_name}`}
        onClick={() => onShowErrors(row)}
        className="min-h-6 font-bold underline"
      >
        Show
      </button>
    ),
  },
  { header: 'Summary', wide: true, cell: (row) => row.summary },
  { header: 'Batch', cell: (row) => row.batch_name },
  { header: 'Format', cell: (row) => row.source_format },
]

export const IMPORT_ERROR_COLUMNS: Column<ImportError>[] = [
  { header: 'Time', cell: (row) => formatTimestamp(row.created_at) },
  { header: 'Result', cell: (row) => <SeverityBadge code={row.error_code} /> },
  { header: 'Code', cell: (row) => row.error_code },
  { header: 'Message', wide: true, cell: (row) => row.error_message },
  { header: 'Business key', cell: (row) => row.business_key },
  source,
]
