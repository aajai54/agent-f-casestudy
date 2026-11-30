import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-react'
import type { Pagination } from '../../types/records'
import { formatCount } from '../../utils/format'
import { PAGE_SIZES } from './pageSizes'

interface Props {
  /** Of the last response. */
  pagination: Pagination
  /** The requested page and size, ahead of `pagination` while loading. */
  page: number
  count: number
  loading: boolean
  onPage: (page: number) => void
  onCount: (count: number) => void
}

export function Pager({ pagination, page, count, loading, onPage, onCount }: Props) {
  const { total } = pagination
  const last = Math.max(pagination.total_pages, 1)
  const start = (page - 1) * count + 1
  const range =
    start > total
      ? `${formatCount(total)} records`
      : `${formatCount(start)}–${formatCount(Math.min(page * count, total))} of ${formatCount(total)}`
  // Records can disappear between requests, which leaves the page past the end.
  const buttons = [
    { label: 'First page', icon: ChevronsLeft, target: 1, off: page <= 1 },
    { label: 'Previous page', icon: ChevronLeft, target: Math.min(page - 1, last), off: page <= 1 },
    { label: 'Next page', icon: ChevronRight, target: page + 1, off: page >= last },
    { label: 'Last page', icon: ChevronsRight, target: last, off: page >= last },
  ]
  return (
    <nav
      aria-label="Pagination"
      className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t border-line px-4 py-2 text-xs"
    >
      <label className="flex items-center gap-2 text-muted">
        Rows per page
        <select
          value={count}
          onChange={(event) => onCount(Number(event.target.value))}
          className="h-10 rounded-lg border border-slate bg-white px-2 text-charcoal"
        >
          {PAGE_SIZES.map((size) => (
            <option key={size}>{size}</option>
          ))}
        </select>
      </label>
      <p role="status">{loading ? 'Loading…' : range}</p>
      <div className="flex items-center">
        {buttons.slice(0, 2).map(renderButton)}
        <span className="px-2 whitespace-nowrap">
          Page {formatCount(page)} of {formatCount(last)}
        </span>
        {buttons.slice(2).map(renderButton)}
      </div>
    </nav>
  )

  function renderButton({ label, icon: Icon, target, off }: (typeof buttons)[number]) {
    return (
      <button
        key={label}
        type="button"
        aria-label={label}
        title={label}
        disabled={off}
        onClick={() => onPage(target)}
        className="flex size-10 items-center justify-center rounded-lg hover:bg-active disabled:cursor-default disabled:opacity-30"
      >
        <Icon aria-hidden className="size-4" />
      </button>
    )
  }
}
