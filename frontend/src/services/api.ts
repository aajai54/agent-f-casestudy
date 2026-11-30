import { API_PREFIX, REQUEST_TIMEOUT_MS } from '../config/app'
import type {
  BankReconciliation,
  ChartResponse,
  DashboardSummary,
  DateRange,
  InvoiceTrendItem,
  OverdueAgeingItem,
  PaymentStatusItem,
  PeriodChartResponse,
  PositionChartResponse,
  TopPartnerItem,
  User,
} from '../types/api'

export class ApiError extends Error {
  readonly status: number | null

  constructor(message: string, status: number | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/** The reason in a 422: a text, or a list of invalid parameters. */
function validationDetail(body: unknown): string {
  const detail = isObject(body) ? body.detail : undefined
  if (typeof detail === 'string') return detail
  if (!Array.isArray(detail)) return ''
  return detail
    .filter(isObject)
    .map(({ loc, msg }) => `${Array.isArray(loc) ? loc.at(-1) : 'request'}: ${msg}`)
    .join('; ')
}

export async function get(
  path: string,
  signal: AbortSignal,
  params?: Record<string, string>,
): Promise<unknown> {
  const query = params ? `?${new URLSearchParams(params)}` : ''
  let response: Response
  let body: unknown
  try {
    response = await fetch(`${API_PREFIX}${path}${query}`, {
      headers: { Accept: 'application/json' },
      signal: AbortSignal.any([signal, AbortSignal.timeout(REQUEST_TIMEOUT_MS)]),
    })
    body = response.ok ? await response.json() : null
  } catch {
    throw new ApiError('The server could not be reached or sent no valid data.')
  }
  if (!response.ok) {
    const detail =
      response.status === 422
        ? validationDetail(await response.json().catch(() => null))
        : ''
    throw new ApiError(
      `The server answered with status ${response.status}${detail && ` (${detail})`}.`,
      response.status,
    )
  }
  return body
}

const rangeParams = ({ from, to }: DateRange) => ({ from_date: from, to_date: to })

export function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export const unexpected = () => new ApiError('The server sent an unexpected response.')

/** Stops a response of another shape before it reaches a chart. */
async function getChart<R extends ChartResponse<unknown>>(
  path: string,
  range: DateRange,
  signal: AbortSignal,
): Promise<R> {
  const body = await get(`/dashboard/charts/${path}`, signal, rangeParams(range))
  if (!isObject(body) || !Array.isArray(body.items)) throw unexpected()
  return body as unknown as R
}

export async function getCurrentUser(signal: AbortSignal): Promise<User> {
  const body = await get('/users/me', signal)
  if (
    !isObject(body) ||
    typeof body.name !== 'string' ||
    typeof body.email !== 'string'
  ) {
    throw unexpected()
  }
  return { name: body.name, email: body.email }
}

/** KPIs and the last imported and last record dates. */
export async function getDashboardSummary(
  range: DateRange,
  signal: AbortSignal,
): Promise<DashboardSummary> {
  const body = await get('/dashboard/kpi', signal, rangeParams(range))
  if (!isObject(body) || !isObject(body.metrics) || !isObject(body.period)) {
    throw unexpected()
  }
  return body as unknown as DashboardSummary
}

export const getInvoiceTrend = (range: DateRange, signal: AbortSignal) =>
  getChart<PeriodChartResponse<InvoiceTrendItem>>('invoice-trend', range, signal)

export const getOverdueAgeing = (range: DateRange, signal: AbortSignal) =>
  getChart<PositionChartResponse<OverdueAgeingItem>>(
    'overdue-ageing',
    range,
    signal,
  )

export const getPaymentStatus = (range: DateRange, signal: AbortSignal) =>
  getChart<PeriodChartResponse<PaymentStatusItem>>(
    'invoice-payment-status',
    range,
    signal,
  )

export const getTopCustomers = (range: DateRange, signal: AbortSignal) =>
  getChart<PeriodChartResponse<TopPartnerItem>>('top-customers', range, signal)

export const getTopSuppliers = (range: DateRange, signal: AbortSignal) =>
  getChart<PeriodChartResponse<TopPartnerItem>>('top-suppliers', range, signal)

export const getBankReconciliation = (range: DateRange, signal: AbortSignal) =>
  getChart<BankReconciliation>('bank-reconciliation', range, signal)
