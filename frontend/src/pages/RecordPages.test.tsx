import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeAll, describe, expect, it } from 'vitest'
import App from '../App'
import { mockBackend } from '../test/backend'

beforeAll(() => Promise.all([import('./DataPage'), import('./HistoryPage')]))

const lineage = {
  batch_id: 'run-1',
  source_file: 'source.csv',
  source_row: 7,
  created_at: '2026-11-30T12:00:00Z',
  updated_at: '2026-11-30T12:00:00Z',
}

const run = {
  id: 'run-1',
  batch_name: 'invoices_20261130',
  source_file: 'invoices.csv',
  file_hash: 'abc',
  source_format: 'csv',
  status: 'COMPLETED_WITH_ERRORS',
  records_read: 1234,
  records_loaded: 1230,
  records_inserted: 1200,
  records_updated: 30,
  records_skipped: 3,
  records_rejected: 1,
  records_flagged: 2,
  summary: null,
  started_at: '2026-11-30T12:00:00Z',
  completed_at: null,
}

const error = {
  id: 1,
  batch_id: 'run-1',
  source_file: 'invoices.csv',
  source_row: 12,
  business_key: 'RE-1',
  error_code: 'INVALID_DATE',
  error_message: 'Invoice date is not valid',
  created_at: '2026-11-30T12:00:00Z',
}

const ROWS: Record<string, object[]> = {
  partners: [
    {
      ...lineage,
      partner_no: 'K1',
      name: 'Beispiel GmbH',
      partner_type: 'customer',
      country: 'DE',
      vat_id: null,
      iban: 'DE00****1234',
      email: null,
      contact_person: null,
      city: 'Kiel',
      created_date: '2020-01-02',
    },
  ],
  invoices: [
    {
      source_file: lineage.source_file,
      created_at: lineage.created_at,
      updated_at: lineage.updated_at,
      direction: 'receivable',
      invoice_no: 'RE-1',
      partner_no: 'K1',
      invoice_date: '2026-01-02',
      due_date: null,
      currency: 'USD',
      net_amount: '9007199254740993.10',
      vat_rate_pct: '19.00',
      vat_amount: '18.50',
      gross_amount: '119.00',
      document_type: 'Rechnung',
      description: null,
      status: 'open',
      offset_account_code: '8400',
    },
  ],
  'bank-transactions': [
    {
      ...lineage,
      id: 1,
      external_tx_id: 'TX-1',
      booking_date: '2026-01-03',
      value_date: null,
      currency: 'EUR',
      amount: '5.50',
      transaction_type: 'debit',
      document_references: ['RE-2026-00478', 'RE-2026-00479'],
      counterparty_name: 'Muster AG',
      counterparty_iban: null,
      remittance_info: 'Test',
      matched_invoice_no: null,
      account_code: null,
      reconciliation_status: 'manual_review',
    },
  ],
  'fx-rates': [
    { ...lineage, id: 1, rate_date: '2026-01-04', currency: 'USD', rate: '1.08500000' },
  ],
  'chart-of-accounts': [
    { ...lineage, account_code: '8400', name: 'Erlöse', account_type: 'revenue', is_active: true },
  ],
  'import-history': [run, { ...run, id: 'run-2', batch_name: 'other', status: 'FAILED' }],
  'import-errors': [
    error,
    { ...error, id: 2, error_code: 'WARNING_VAT' },
    { ...error, id: 3, error_code: 'DUPLICATE' },
    { ...error, id: 4, error_code: 'Added Corrected Data' },
    { ...error, id: 5, error_code: 'Added Latest Record' },
    { ...error, id: 6, error_code: 'Invalid Data' },
  ],
}

type Override = Parameters<typeof mockBackend>[0]

/** Every list has `total` records, of which each page repeats the same rows. */
function setup(path: string, { total = 60, override }: { total?: number; override?: Override } = {}) {
  const { urls } = mockBackend((url) => {
    const special = override?.(url)
    if (special) return special
    const items = ROWS[url.pathname.replace('/api/v1/', '')]
    if (!items) return undefined
    const page = Number(url.searchParams.get('page'))
    const count = Number(url.searchParams.get('count'))
    return Response.json({
      items: (page - 1) * count < total ? items : [],
      pagination: { page, count, total, total_pages: Math.ceil(total / count) },
    })
  })
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
  const requests = () =>
    urls
      .filter((url) => !url.pathname.endsWith('/users/me'))
      .map((url) => url.pathname.replace('/api/v1', '') + url.search)
  return { requests, last: () => requests().at(-1) }
}

const table = (name: string) => screen.findByRole('table', { name })
const click = (role: string, name: string) => userEvent.click(screen.getByRole(role, { name }))
const FIRST = '?page=1&count=25'

describe('data page', () => {
  it('opens Partners and requests only those', async () => {
    const { requests } = setup('/data')
    const partners = await table('Partners')
    expect(within(partners).getByText('Beispiel GmbH')).toBeVisible()
    expect(within(partners).getByText('source.csv, row 7')).toBeVisible()
    expect(screen.getByRole('tab', { name: 'Partners' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual([
      'Partners',
      'Invoices',
      'Transactions',
      'Forex Rate',
      'Chart of Accounts',
    ])
    expect(requests()).toEqual([`/partners${FIRST}`])
  })

  it.each([
    // The net amount is not representable as a JavaScript number.
    ['Invoices', 'Invoices', '/invoices', ['9,007,199,254,740,993.10', '18.50', '19.00', 'USD', 'Receivable', 'source.csv']],
    ['Transactions', 'Transactions', '/bank-transactions', ['5.50', 'Debit', 'RE-2026-00478, RE-2026-00479', 'Manual review']],
    ['Forex Rate', 'Forex rates', '/fx-rates', ['1.08500000', '4 Jan 2026']],
    ['Chart of Accounts', 'Chart of accounts', '/chart-of-accounts', ['Erlöse', 'Yes']],
  ])('tab %s shows its records', async (tab, name, path, texts) => {
    const { last } = setup('/data')
    await table('Partners')
    await click('tab', tab)
    const shown = await table(name)
    for (const text of texts) expect(within(shown).getByText(text)).toBeVisible()
    expect(last()).toBe(`${path}${FIRST}`)
    expect(screen.queryByRole('table', { name: 'Partners' })).not.toBeInTheDocument()
  })

  it('shows a dash for a transaction without references', async () => {
    setup('/data?tab=transactions', {
      override: (url) =>
        url.pathname.endsWith('/bank-transactions')
          ? Response.json({
              items: [{ ...ROWS['bank-transactions'][0], document_references: [] }],
              pagination: { page: 1, count: 25, total: 1, total_pages: 1 },
            })
          : undefined,
    })
    const shown = await table('Transactions')
    const headers = within(shown).getAllByRole('columnheader').map((cell) => cell.textContent)
    const cells = within(shown).getAllByRole('cell')
    expect(cells[headers.indexOf('References')]).toHaveTextContent('–')
  })

  it('moves between tabs with the keyboard', async () => {
    setup('/data')
    await table('Partners')
    screen.getByRole('tab', { name: 'Partners' }).focus()
    await userEvent.keyboard('{ArrowLeft}')
    expect(screen.getByRole('tab', { name: 'Chart of Accounts' })).toHaveFocus()
    expect(await table('Chart of accounts')).toBeVisible()
    await userEvent.keyboard('{Home}')
    expect(await table('Partners')).toBeVisible()
  })

  it('takes the tab from the URL and falls back to the first', async () => {
    setup('/data?tab=unknown')
    expect(await table('Partners')).toBeVisible()
  })

  it('opens the tab in the URL', async () => {
    setup('/data?tab=invoices')
    expect(await table('Invoices')).toBeVisible()
  })
})

describe('pagination', () => {
  it('requests each page from the backend', async () => {
    const { last } = setup('/data')
    await table('Partners')
    const steps = [
      ['Next page', 2, '26–50 of 60'],
      ['Last page', 3, '51–60 of 60'],
      ['Previous page', 2, '26–50 of 60'],
      ['First page', 1, '1–25 of 60'],
    ] as const
    expect(screen.getByRole('button', { name: 'Previous page' })).toBeDisabled()
    for (const [button, page, range] of steps) {
      await click('button', button)
      expect(await screen.findByText(range)).toBeVisible()
      expect(last()).toBe(`/partners?page=${page}&count=25`)
      expect(screen.getByText(`Page ${page} of 3`)).toBeVisible()
      if (page === 3) expect(screen.getByRole('button', { name: 'Next page' })).toBeDisabled()
    }
  })

  it('returns to page 1 when the page size changes', async () => {
    const { last } = setup('/data')
    await table('Partners')
    await click('button', 'Next page')
    await userEvent.selectOptions(screen.getByLabelText('Rows per page'), '50')
    expect(await screen.findByText('1–50 of 60')).toBeVisible()
    expect(last()).toBe('/partners?page=1&count=50')
  })

  it('starts each tab on page 1 without filter', async () => {
    const { last } = setup('/data')
    await table('Partners')
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2020-01-01' } })
    await click('button', 'Next page')
    await click('tab', 'Invoices')
    await table('Invoices')
    expect(last()).toBe(`/invoices${FIRST}`)
    expect(screen.getByLabelText('From')).toHaveValue('')
  })

  it('can return when records disappeared and the page is past the end', async () => {
    let shrunk = false
    const { last } = setup('/data', {
      override: (url) => {
        if (!shrunk || !url.pathname.endsWith('/partners')) return undefined
        const page = Number(url.searchParams.get('page'))
        return Response.json({
          items: page === 1 ? ROWS.partners : [],
          pagination: { page, count: 25, total: 1, total_pages: 1 },
        })
      },
    })
    await table('Partners')
    shrunk = true
    await click('button', 'Last page')
    expect(await screen.findByText('No records on this page')).toBeVisible()
    await click('button', 'Previous page')
    expect(await table('Partners')).toBeVisible()
    expect(last()).toBe(`/partners${FIRST}`)
  })
})

describe('date filter', () => {
  it('filters in the backend, returns to page 1 and can be cleared', async () => {
    const { last } = setup('/data?tab=invoices')
    await table('Invoices')
    await click('button', 'Next page')
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2026-01-01' } })
    await waitFor(() => expect(last()).toBe(`/invoices${FIRST}&date_from=2026-01-01`))
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2026-02-01' } })
    await waitFor(() =>
      expect(last()).toBe(`/invoices${FIRST}&date_from=2026-01-01&date_until=2026-02-01`),
    )
    await click('button', 'Clear')
    await waitFor(() => expect(last()).toBe(`/invoices${FIRST}`))
  })

  it('sends no request for an invalid range', async () => {
    const { requests } = setup('/data')
    await table('Partners')
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2020-01-01' } })
    await waitFor(() => expect(requests()).toHaveLength(2))
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2021-01-01' } })
    expect(screen.getByRole('alert')).toHaveTextContent('From must not be after To.')
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '0002-01-01' } })
    expect(screen.getByRole('alert')).toHaveTextContent('Enter a complete date.')
    expect(requests()).toHaveLength(2)
  })
})

describe('table states', () => {
  it('shows a skeleton while loading', async () => {
    setup('/data', {
      override: (url) =>
        url.pathname.endsWith('/partners') ? new Promise<Response>(() => {}) : undefined,
    })
    expect(await screen.findByTestId('skeleton')).toBeVisible()
  })

  it('distinguishes no records from none in the period', async () => {
    setup('/data', { total: 0 })
    expect(await screen.findByText('No records yet')).toBeVisible()
    expect(screen.getByText('0 records')).toBeVisible()
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2020-01-01' } })
    expect(await screen.findByText('No records in this period')).toBeVisible()
  })

  it.each([
    ['an error', () => new Response(null, { status: 500 })],
    ['another shape', () => Response.json({ items: [] })],
  ])('shows %s and retries', async (_, answer) => {
    let failing = true
    setup('/data', {
      override: (url) => (failing && url.pathname.endsWith('/partners') ? answer() : undefined),
    })
    expect(await screen.findByRole('alert')).toBeVisible()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    failing = false
    await click('button', 'Retry')
    expect(await table('Partners')).toBeVisible()
  })
})

describe('history page', () => {
  it('opens the import history with statuses and counts', async () => {
    const { requests } = setup('/history')
    const history = await table('Import history')
    expect(within(history).getByText('Completed with errors')).toBeVisible()
    expect(within(history).getByText('Failed')).toBeVisible()
    expect(within(history).getAllByText('1,234')).toHaveLength(2)
    expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual([
      'Import History',
      'Import Errors',
    ])
    expect(requests()).toEqual([`/import-history${FIRST}`])
  })

  it('shows all errors, with warnings marked', async () => {
    const { last } = setup('/history')
    await table('Import history')
    await click('tab', 'Import Errors')
    const errors = await table('Import errors')
    expect(within(errors).getAllByText('Invoice date is not valid')).toHaveLength(6)
    expect(within(errors).getAllByText('Error')).toHaveLength(2)
    expect(within(errors).getAllByText('Resolved')).toHaveLength(3)
    expect(within(errors).getByText('Warning')).toBeVisible()
    expect(last()).toBe(`/import-errors${FIRST}`)
  })

  it('shows the errors of one run, keeping it when paging, and all again', async () => {
    const { last } = setup('/history')
    await table('Import history')
    await click('button', 'Show errors of other')
    await table('Import errors')
    expect(last()).toBe(`/import-errors${FIRST}&import_run_id=run-2`)
    await click('button', 'Next page')
    await waitFor(() => expect(last()).toBe('/import-errors?page=2&count=25&import_run_id=run-2'))
    await click('button', 'Show all errors')
    await waitFor(() => expect(last()).toBe(`/import-errors${FIRST}`))
  })
})
