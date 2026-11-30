import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { CHART_COLORS } from '../components/charts/palette'
import { mockBackend, responses } from '../test/backend'
import { defaultRange } from '../utils/dates'
import DashboardPage from './DashboardPage'

const TABLES = ['Overdue ageing', 'Invoice payment status']
const CHARTS = [
  'Monthly invoice trend',
  'Top customers',
  'Top suppliers',
  'Bank reconciliation',
]
const SECTIONS = [...CHARTS, ...TABLES]

const card = (name: string) => screen.getByRole('region', { name })
// Recharts draws its bars after the data has been rendered.
const bars = (name: string) => card(name).querySelectorAll('path.recharts-rectangle')
const loaded = () =>
  waitFor(() => expect(screen.queryByTestId('skeleton')).not.toBeInTheDocument())

const topPartner = (number: string, amount: string | null) => ({
  partner_number: number,
  partner_name: `Partner ${number}`,
  invoice_count: 1,
  total_invoiced_eur: amount,
  paid_amount_eur: '0.00',
  outstanding_amount_eur: amount,
  missing_fx_rate_count: 0,
})
const rows = (name: string) =>
  within(card(name))
    .getAllByRole('row')
    .map((row) => [...row.children].map((cell) => cell.textContent))
const answerChart = (chart: string, items: object[]) =>
  mockBackend((url) =>
    url.pathname.endsWith(`/charts/${chart}`) ? Response.json({ items }) : undefined,
  )
const showTable = (name: string) =>
  userEvent.click(screen.getByRole('button', { name: `Show table: ${name}` }))

async function renderLoaded() {
  render(<DashboardPage />)
  await loaded()
}

describe('dashboard', () => {
  it('shows skeletons while loading', () => {
    mockBackend(() => new Promise<Response>(() => {}))
    render(<DashboardPage />)
    expect(screen.getAllByTestId('skeleton')).toHaveLength(7 + SECTIONS.length)
  })

  it('requests the summary and all charts with the default range', async () => {
    const { urls } = mockBackend()
    await renderLoaded()
    const { from, to } = defaultRange()
    expect(urls).toHaveLength(1 + SECTIONS.length)
    for (const url of urls) {
      expect(url.search).toBe(`?from_date=${from}&to_date=${to}`)
    }
  })

  it('shows seven KPIs without inventing missing amounts', async () => {
    mockBackend()
    await renderLoaded()
    const kpis = within(card('Key figures'))
    expect(kpis.getAllByRole('article')).toHaveLength(7)
    expect(kpis.getByText('€1,234,567.89')).toBeVisible()
    expect(kpis.getAllByText('Not available')).toHaveLength(2)
    expect(kpis.getByText('Not calculated yet')).toBeVisible()
    expect(kpis.getByText('An exchange rate is missing')).toBeVisible()
    expect(kpis.getByText('€1,000.25')).toBeVisible()
    expect(kpis.getAllByText(/^Past due/)).toHaveLength(1)
  })

  it('does not mark a negative balance as past due', async () => {
    const kpi = responses['/dashboard/kpi'] as { metrics: object }
    mockBackend((url) =>
      url.pathname.endsWith('/kpi')
        ? Response.json({ ...kpi, metrics: { ...kpi.metrics, overdue_receivables_eur: -20.5 } })
        : undefined,
    )
    await renderLoaded()
    const kpis = within(card('Key figures'))
    expect(kpis.getByText('-€20.50')).toBeVisible()
    expect(kpis.queryByText(/^Past due/)).not.toBeInTheDocument()
  })

  it('shows import metadata and the details section', async () => {
    mockBackend()
    await renderLoaded()
    const status = card('Filters and data status')
    expect(status).toHaveTextContent(/Last imported30 Nov 2026/)
    expect(status).toHaveTextContent(/Last record29 Nov 2026/)
    expect(card('Dashboard Details')).toHaveTextContent('Invoice in the period29 Nov 2026')
  })

  it.each(CHARTS)('draws %s and offers it as a table', async (name) => {
    mockBackend()
    await renderLoaded()
    await waitFor(() => expect(bars(name).length).toBeGreaterThan(0))
    await userEvent.click(screen.getByRole('button', { name: `Show table: ${name}` }))
    expect(within(card(name)).getByRole('table')).toBeVisible()
  })

  it('draws two partners with the same name as two bars', async () => {
    mockBackend()
    await renderLoaded()
    await waitFor(() => expect(bars('Top customers')).toHaveLength(2))
  })

  it.each([
    ['Monthly invoice trend', '3 invoices'],
    ['Bank reconciliation', '2 transactions'],
    ['Overdue ageing', null],
    ['Invoice payment status', '2 invoices'],
    ['Top customers', null],
  ])('tells for %s which records are left out: %s', async (name, records) => {
    mockBackend()
    await renderLoaded()
    if (records) {
      expect(card(name)).toHaveTextContent(
        `Partial total: ${records} without an exchange rate left out.`,
      )
    } else {
      expect(card(name)).not.toHaveTextContent('Partial total')
    }
  })

  it('labels a bar without amount as not available', async () => {
    answerChart('top-suppliers', [topPartner('S1', null)])
    await renderLoaded()
    await waitFor(() => expect(card('Top suppliers')).toHaveTextContent('Not available'))
  })

  it('keeps the label of an empty category', async () => {
    const items = [
      { status: 'matched', transaction_count: 5, total_amount_eur: '7.00', missing_fx_rate_count: 0 },
      { status: 'suggested', transaction_count: 0, total_amount_eur: '0.00', missing_fx_rate_count: 0 },
    ]
    mockBackend((url) =>
      url.pathname.endsWith('/bank-reconciliation')
        ? Response.json({ items, missing_fx_rate_count: 0 })
        : undefined,
    )
    await renderLoaded()
    await waitFor(() => expect(card('Bank reconciliation')).toHaveTextContent(/0 ?· ?€0/))
  })

  it('shows the trend with credit notes, as received', async () => {
    mockBackend()
    await renderLoaded()
    const legend = within(card('Monthly invoice trend')).getAllByRole('listitem')
    expect(legend.map((item) => item.textContent)).toEqual([
      'Customer invoices',
      'Supplier invoices',
      'Credit notes',
    ])
    await showTable('Monthly invoice trend')
    expect(rows('Monthly invoice trend')).toEqual([
      ['Month', 'Customer invoices', 'Supplier invoices', 'Credit notes', 'Total', 'Invoices'],
      ['Oct 26', '€120.10', '€80.20', '€30.05', '€170.25', '4'],
    ])
  })

  it('draws credit notes below the axis', async () => {
    mockBackend()
    await renderLoaded()
    const bar = (color: string) =>
      card('Monthly invoice trend').querySelector(`path.recharts-rectangle[fill="${color}"]`)
    const zero = () =>
      Number(
        card('Monthly invoice trend')
          .querySelector('.recharts-reference-line-line')
          ?.getAttribute('y1'),
      )
    await waitFor(() => expect(bar(CHART_COLORS.creditNotes)).not.toBeNull())
    const span = (color: string) => {
      const y = Number(bar(color)?.getAttribute('y'))
      const end = y + Number(bar(color)?.getAttribute('height'))
      return [Math.min(y, end), Math.max(y, end)]
    }
    expect(zero()).toBeGreaterThan(0)
    expect(span(CHART_COLORS.creditNotes)[0]).toBeCloseTo(zero())
    expect(span(CHART_COLORS.creditNotes)[1]).toBeGreaterThan(zero())
    expect(span(CHART_COLORS.customer)[1]).toBeCloseTo(zero())
    expect(span(CHART_COLORS.supplier)[1]).toBeCloseTo(span(CHART_COLORS.customer)[0])
  })

  it('lists the unpaid documents, with one side each', async () => {
    mockBackend()
    await renderLoaded()
    expect(rows('Overdue ageing')).toEqual([
      ['Age', 'Invoice no', 'Partner name', 'Receivables', 'Payables'],
      ['More than 90 days', 'RE-1', 'Beispiel GmbH', '€1,000.50', '–'],
      ['1-30 days', 'RE-2', 'Beispiel GmbH', '–', '€20.00'],
      ['Not overdue', 'ER-1', '–', '–', '€30.00'],
      ['Not overdue', 'ER-2', 'Muster AG', '–', 'Not available'],
      ['Not overdue', 'RE-3', 'Beispiel GmbH', 'Not available', '–'],
    ])
    expect(card('Overdue ageing')).toHaveTextContent(
      'As of 30 Nov 2026, EUR. 5 unpaid documents, 2 overdue.',
    )
  })

  it('lists the payment status per partner, with its sign', async () => {
    mockBackend()
    await renderLoaded()
    expect(rows('Invoice payment status')).toEqual([
      ['Status', 'Partner name', 'Invoices count', 'Amount'],
      ['Pending', 'Beispiel GmbH', '2', '€150.00'],
      ['Pending', 'Beispiel GmbH', '2', '-€95.00'],
      ['Pending', '–', '2', '€10.00'],
      ['Partially completed', '–', '2', '€15.00'],
      ['Overpaid', 'Muster AG', '2', 'Not available'],
    ])
  })

  it.each(TABLES)('always shows %s as a table, with unique keys', async (name) => {
    const log = vi.spyOn(console, 'error')
    mockBackend()
    await renderLoaded()
    expect(within(card(name)).getByRole('table')).toBeVisible()
    expect(within(card(name)).queryByRole('button')).not.toBeInTheDocument()
    expect(log).not.toHaveBeenCalled()
  })

  it('draws a customer with credit notes only to the left, with its label on the right', async () => {
    answerChart('top-customers', [topPartner('K1', '300.00'), topPartner('K2', '-100.00')])
    await renderLoaded()
    await waitFor(() => expect(bars('Top customers')).toHaveLength(2))
    const zero = Number(
      card('Top customers').querySelector('.recharts-reference-line-line')?.getAttribute('x1'),
    )
    const [first, second] = [...bars('Top customers')].map((bar) => {
      const x = Number(bar.getAttribute('x'))
      const end = x + Number(bar.getAttribute('width'))
      return [Math.min(x, end), Math.max(x, end)]
    })
    expect(first[0]).toBeCloseTo(zero)
    expect(second[1]).toBeCloseTo(zero)
    expect(second[0]).toBeLessThan(zero)
    const label = within(card('Top customers')).getByText('-€100')
    expect(Number(label.getAttribute('x'))).toBeCloseTo(zero + 5)
  })

  it.each([
    ['Top customers', 'Sales', 'Sales in the period: invoices minus credit notes, EUR'],
    ['Top suppliers', 'Invoiced', 'Supplier invoices in the period without credit notes, EUR'],
  ])('names the amount of %s: %s', async (name, column, subtitle) => {
    mockBackend()
    await renderLoaded()
    expect(card(name)).toHaveTextContent(subtitle)
    await showTable(name)
    expect(rows(name)[0]).toContain(column)
  })

  it.each([231, 250, 600])('draws the horizontal bars in a card of %i px', async (width) => {
    const size = new DOMRect(0, 0, width, 300)
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue(size)
    vi.stubGlobal(
      'ResizeObserver',
      class {
        callback: ResizeObserverCallback
        constructor(callback: ResizeObserverCallback) {
          this.callback = callback
        }
        observe() {
          this.callback([{ contentRect: size } as ResizeObserverEntry], this)
        }
        unobserve() {}
        disconnect() {}
      },
    )
    mockBackend()
    await renderLoaded()
    for (const name of ['Top customers', 'Top suppliers', 'Bank reconciliation']) {
      await waitFor(() => expect(bars(name).length).toBeGreaterThan(0))
      for (const bar of bars(name)) {
        expect(Number(bar.getAttribute('width'))).toBeGreaterThan(30)
      }
    }
  })

  it('does not request the removed endpoints', async () => {
    const { paths } = mockBackend()
    await renderLoaded()
    const called = paths().filter((path) => /outstanding-balances|import-results/.test(path))
    expect(called).toEqual([])
  })

  it.each([
    ['from_date must not be after to_date', 'from_date must not be after to_date'],
    [[{ loc: ['query', 'from_date'], msg: 'must be a date' }], 'from_date: must be a date'],
  ])('shows the reason of a 422: %j', async (detail, text) => {
    mockBackend((url) =>
      url.pathname.endsWith('/kpi') ? Response.json({ detail }, { status: 422 }) : undefined,
    )
    await renderLoaded()
    expect(screen.getByRole('alert')).toHaveTextContent(`status 422 (${text}).`)
  })

  it('requests only paths under /dashboard', async () => {
    const { paths } = mockBackend()
    await renderLoaded()
    expect(paths().every((path) => path.startsWith('/api/v1/dashboard/'))).toBe(true)
  })

  it('shows an empty state', async () => {
    mockBackend((url) =>
      url.pathname.includes('/charts/') ? Response.json({ items: [] }) : undefined,
    )
    await renderLoaded()
    expect(screen.getAllByText('No data in this period')).toHaveLength(SECTIONS.length)
  })

  it.each([
    ['an error', () => new Response(null, { status: 404 })],
    ['another shape', () => Response.json({ detail: 'x' })],
  ])('limits %s to its card and can retry', async (_, answer) => {
    let failing = true
    mockBackend((url) =>
      failing && url.pathname.endsWith('/top-customers') ? answer() : undefined,
    )
    await renderLoaded()
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    failing = false
    await userEvent.click(within(card('Top customers')).getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
    await loaded()
  })

  it('shows no amounts when the summary fails', async () => {
    mockBackend((url) =>
      url.pathname.endsWith('/dashboard/kpi') ? new Response(null, { status: 500 }) : undefined,
    )
    await renderLoaded()
    expect(within(card('Key figures')).getByRole('alert')).toHaveTextContent('status 500')
    expect(screen.queryByRole('article')).not.toBeInTheDocument()
  })
})

describe('date filter', () => {
  it('refetches everything, keeping the old result until then', async () => {
    const { urls } = mockBackend()
    await renderLoaded()
    const before = urls.length
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2020-01-01' } })
    expect(card('Key figures')).toHaveAttribute('aria-busy', 'true')
    expect(within(card('Key figures')).getAllByRole('article')).toHaveLength(7)
    await waitFor(() => expect(card('Key figures')).toHaveAttribute('aria-busy', 'false'))
    const refetched = urls.slice(before)
    expect(refetched).toHaveLength(1 + SECTIONS.length)
    expect(refetched.every((url) => url.searchParams.get('from_date') === '2020-01-01')).toBe(true)
  })

  it.each([
    ['2999-01-01', 'From must not be after To.'],
    ['', 'Enter both dates.'],
    ['0002-01-01', 'Enter both dates.'],
  ])('rejects %j without a request, and reset restores the default', async (value, message) => {
    const { urls } = mockBackend()
    await renderLoaded()
    const before = urls.length
    fireEvent.change(screen.getByLabelText('From'), { target: { value } })
    expect(screen.getByRole('alert')).toHaveTextContent(message)
    expect(urls).toHaveLength(before)
    await userEvent.click(screen.getByRole('button', { name: 'Reset' }))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByLabelText('From')).toHaveValue(defaultRange().from)
  })

  it('ignores a late answer for an earlier range', async () => {
    let release = () => {}
    mockBackend((url) => {
      if (!url.pathname.endsWith('/top-suppliers')) return undefined
      const items = [
        {
          partner_number: 'S1',
          partner_name: `From ${url.searchParams.get('from_date')}`,
          invoice_count: 1,
          total_invoiced_eur: '1.00',
          paid_amount_eur: '0.00',
          outstanding_amount_eur: '1.00',
          missing_fx_rate_count: 0,
        },
      ]
      if (url.searchParams.get('from_date') !== '2019-01-01') return Response.json({ items })
      return new Promise((resolve) => {
        release = () => resolve(Response.json({ items }))
      })
    })
    await renderLoaded()
    await userEvent.click(screen.getByRole('button', { name: 'Show table: Top suppliers' }))
    const input = screen.getByLabelText('From')
    fireEvent.change(input, { target: { value: '2019-01-01' } })
    fireEvent.change(input, { target: { value: '2020-01-01' } })
    expect(await within(card('Top suppliers')).findByText('From 2020-01-01')).toBeInTheDocument()
    release()
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(card('Top suppliers')).toHaveTextContent('From 2020-01-01')
  })
})
