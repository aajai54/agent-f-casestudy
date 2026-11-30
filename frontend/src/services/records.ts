import type {
  BankTransaction,
  ChartOfAccount,
  FxRate,
  ImportError,
  ImportRun,
  Invoice,
  ListLoader,
  Page,
  Partner,
} from '../types/records'
import { get, isObject, unexpected } from './api'

function list<T>(path: string, filters: Record<string, string> = {}): ListLoader<T> {
  return async (query, signal) => {
    const body = await get(path, signal, {
      page: String(query.page),
      count: String(query.count),
      ...(query.from && { date_from: query.from }),
      ...(query.to && { date_until: query.to }),
      ...filters,
    })
    if (
      !isObject(body) ||
      !Array.isArray(body.items) ||
      !isObject(body.pagination) ||
      typeof body.pagination.total !== 'number' ||
      typeof body.pagination.total_pages !== 'number'
    ) {
      throw unexpected()
    }
    return body as unknown as Page<T>
  }
}

export const getPartners = list<Partner>('/partners')
export const getInvoices = list<Invoice>('/invoices')
export const getBankTransactions = list<BankTransaction>('/bank-transactions')
export const getFxRates = list<FxRate>('/fx-rates')
export const getChartOfAccounts = list<ChartOfAccount>('/chart-of-accounts')
export const getImportHistory = list<ImportRun>('/import-history')

/** All errors, or those of one import run. */
export const importErrors = (runId: string | null) =>
  list<ImportError>('/import-errors', runId ? { import_run_id: runId } : {})
