import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeAll, describe, expect, it, vi } from 'vitest'
import App from './App'
import { mockBackend } from './test/backend'

// Lazy chunks are slow on their first import.
beforeAll(() =>
  Promise.all([
    import('./pages/DashboardPage'),
    import('./pages/DataPage'),
    import('./pages/HistoryPage'),
  ]),
)

function renderApp(path = '/data') {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('startup', () => {
  it('shows only the loader until the user is known', () => {
    const { paths } = mockBackend(() => new Promise<Response>(() => {}))
    renderApp('/')
    expect(screen.getByRole('status')).toHaveTextContent('Loading')
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    expect(paths()).toEqual(['/api/v1/users/me'])
  })

  it.each([
    ['an error status', () => new Response(null, { status: 503 })],
    ['a network error', () => Promise.reject(new TypeError('failed'))],
    ['HTML instead of JSON', () => new Response('<html>')],
    ['another shape', () => Response.json({ email: 'x@example.com' })],
  ])('stops on %s and calls nothing else', async (_, answer) => {
    const { paths } = mockBackend(answer)
    renderApp('/')
    expect(await screen.findByText('No response from backend')).toBeVisible()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    expect(paths()).toEqual(['/api/v1/users/me'])
  })

  it('treats a timeout as no response', async () => {
    const timeout = new AbortController()
    vi.spyOn(AbortSignal, 'timeout').mockReturnValue(timeout.signal)
    vi.stubGlobal(
      'fetch',
      (_: string, { signal }: RequestInit) =>
        new Promise((_resolve, reject) => {
          signal!.addEventListener('abort', () => reject(new Error('aborted')))
        }),
    )
    renderApp()
    timeout.abort()
    expect(await screen.findByText('No response from backend')).toBeVisible()
  })

  it('retries and then shows the application', async () => {
    let down = true
    mockBackend(() => (down ? new Response(null, { status: 503 }) : undefined))
    renderApp()
    const retry = await screen.findByRole('button', { name: 'Retry' })
    down = false
    await userEvent.click(retry)
    expect(await screen.findByText('Test User')).toBeVisible()
    expect(screen.getByText('test@example.com')).toBeVisible()
    expect(screen.getByText('Financial Analytics Portal')).toBeVisible()
  })
})

describe('navigation', () => {
  it('opens the pages and marks the current one', async () => {
    mockBackend()
    renderApp('/')
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Home' })).toHaveAttribute('aria-current', 'page')
    for (const name of ['Data', 'History']) {
      await userEvent.click(screen.getByRole('link', { name }))
      expect(await screen.findByRole('heading', { name })).toBeVisible()
      expect(screen.getByRole('link', { name })).toHaveAttribute('aria-current', 'page')
      expect(screen.getByRole('link', { name: 'Home' })).not.toHaveAttribute('aria-current')
    }
  })

  it('redirects unknown paths to the dashboard', async () => {
    mockBackend()
    renderApp('/unknown')
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
  })
})
