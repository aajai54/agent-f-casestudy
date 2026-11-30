import { vi } from 'vitest'

const period = {
  from_date: '2026-05-30',
  to_date: '2026-11-30',
  reporting_date: '2026-11-30',
}
const position = { reporting_date: '2026-11-30', currency: 'EUR' }

const partner = (number: string, name: string) => ({
  partner_number: number,
  partner_name: name,
  invoice_count: 3,
  total_invoiced_eur: '300.00',
  paid_amount_eur: '200.00',
  outstanding_amount_eur: '100.00',
  missing_fx_rate_count: 0,
})

const ageing = (
  invoice_no: string,
  partner_number: string | null,
  partner_name: string | null,
  receivables_eur: string | null,
  payables_eur: string | null,
  days_overdue: number,
) => ({
  age:
    days_overdue > 90 ? 'More than 90 days' : days_overdue > 0 ? '1-30 days' : 'Not overdue',
  days_overdue,
  due_date: '2026-11-01',
  invoice_no,
  partner_number,
  partner_name,
  receivables_eur,
  payables_eur,
})

const paymentStatus = (
  status: string,
  partner_number: string | null,
  partner_name: string | null,
  amount_eur: string | null,
) => ({
  status,
  partner_number,
  partner_name,
  invoice_count: 2,
  amount_eur,
  missing_fx_rate_count: 0,
})

/** Test data in the shape of the API contracts. KPI amounts are numbers, others strings. */
export const responses: Record<string, unknown> = {
  '/users/me': { name: 'Test User', email: 'test@example.com' },
  '/dashboard/kpi': {
    period,
    currency: 'EUR',
    metrics: {
      total_invoices: 45,
      total_invoiced_eur: 1234567.89,
      total_receivables: 1000.25,
      outstanding_receivables_eur: 1500.5,
      outstanding_payables_eur: null,
      overdue_receivables_eur: 250,
      overdue_payables_eur: 0,
      unmatched_transactions: 0,
      import_errors: 5,
      last_imported_at: '2026-11-30T12:30:00Z',
      latest_record_at: '2026-11-29T00:00:00Z',
    },
  },
  '/dashboard/charts/invoice-trend': {
    period,
    items: [
      {
        period: '2026-10',
        customer_invoice_amount: '120.10',
        supplier_invoice_amount: '80.20',
        credit_notes: '30.05',
        total_invoice_amount: '170.25',
        invoice_count: 4,
        missing_fx_rate_count: 3,
      },
    ],
  },
  '/dashboard/charts/overdue-ageing': {
    ...position,
    items: [
      ageing('RE-1', 'K00001', 'Beispiel GmbH', '1000.50', '0.00', 274),
      ageing('RE-2', 'K00002', 'Beispiel GmbH', '0.00', '20.00', 5),
      ageing('ER-1', null, null, '0.00', '30.00', 0),
      ageing('ER-2', 'S00001', 'Muster AG', '0.00', null, 0),
      ageing('RE-3', 'K00001', 'Beispiel GmbH', null, '0.00', 0),
    ],
  },
  '/dashboard/charts/invoice-payment-status': {
    period,
    items: [
      paymentStatus('pending', 'K00001', 'Beispiel GmbH', '150.00'),
      paymentStatus('pending', 'K00002', 'Beispiel GmbH', '-95.00'),
      paymentStatus('pending', null, null, '10.00'),
      paymentStatus('partially_completed', null, null, '15.00'),
      { ...paymentStatus('overpaid', 'S00001', 'Muster AG', null), missing_fx_rate_count: 2 },
    ],
  },
  // Two different partners with the same name.
  '/dashboard/charts/top-customers': {
    period,
    items: [partner('K00001', 'Beispiel GmbH'), partner('K00002', 'Beispiel GmbH')],
  },
  '/dashboard/charts/top-suppliers': { period, items: [partner('S00001', 'Muster AG')] },
  '/dashboard/charts/bank-reconciliation': {
    period,
    items: [
      {
        status: 'manual_review',
        transaction_count: 12,
        total_amount_eur: '18.00',
        missing_fx_rate_count: 2,
      },
    ],
    missing_fx_rate_count: 2,
  },
}

type Override = (url: URL) => Response | Promise<Response> | undefined

/** Replaces fetch. `override` answers single requests differently. */
export function mockBackend(override: Override = () => undefined) {
  const urls: URL[] = []
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input, 'http://localhost')
    urls.push(url)
    const special = override(url)
    if (special) return special
    const body = responses[url.pathname.replace('/api/v1', '')]
    return body ? Response.json(body) : new Response(null, { status: 404 })
  })
  return { urls, paths: () => urls.map((url) => url.pathname) }
}
