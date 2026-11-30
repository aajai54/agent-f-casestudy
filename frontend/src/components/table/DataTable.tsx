import { RotateCcw } from 'lucide-react'
import { useCallback, useId, useState, type ReactNode } from 'react'
import { useApi } from '../../hooks/useApi'
import type { ListLoader } from '../../types/records'
import { optionalRangeError } from '../../utils/dates'
import { DateField } from '../ui/DateField'
import { ErrorMessage } from '../ui/ErrorMessage'
import { Skeleton } from '../ui/Skeleton'
import { DEFAULT_PAGE_SIZE } from './pageSizes'
import { Pager } from './Pager'

export interface Column<T> {
  header: string
  cell: (row: T) => ReactNode
  align?: 'right'
  /** For long text, which wraps instead of widening the table. */
  wide?: boolean
}

interface Props<T> {
  /** Names the table for screen readers. */
  label: string
  columns: Column<T>[]
  /** Must be a stable function; a new one loads the data again. */
  load: ListLoader<T>
  rowKey: (row: T) => string | number
  /** What the date filter applies to, such as "Invoice date". */
  dateLabel: string
}

const NO_DATES = { from: '', to: '' }

/**
 * Table with pagination and date filter in the backend. Give it a `key` per data
 * source, so that page and filter start anew.
 */
export function DataTable<T>({ label, columns, load, rowKey, dateLabel }: Props<T>) {
  const errorId = useId()
  const [dates, setDates] = useState(NO_DATES)
  // `from` and `to` are the last valid dates; invalid ones send no request.
  const [query, setQuery] = useState({ page: 1, count: DEFAULT_PAGE_SIZE, ...NO_DATES })
  const { data, error, loading, reload } = useApi(
    useCallback((signal: AbortSignal) => load(query, signal), [load, query]),
  )
  const dateError = optionalRangeError(dates)

  function changeDates(next: typeof dates) {
    setDates(next)
    const changed = next.from !== query.from || next.to !== query.to
    if (changed && !optionalRangeError(next)) setQuery({ ...query, ...next, page: 1 })
  }

  let content
  if (error) {
    content = <ErrorMessage message={error} onRetry={reload} />
  } else if (!data) {
    content = <Skeleton className="m-4 h-72" />
  } else if (data.items.length === 0) {
    content = (
      <p className="flex min-h-40 items-center justify-center p-4 text-center text-muted">
        {data.pagination.total > 0
          ? 'No records on this page'
          : query.from || query.to
            ? 'No records in this period'
            : 'No records yet'}
      </p>
    )
  } else {
    content = (
      <div
        role="region"
        aria-label={`${label}, scrollable`}
        tabIndex={0}
        className="overflow-x-auto -outline-offset-2"
      >
        <table aria-label={label} className="w-full text-xs">
          <thead className="bg-active">
            <tr>
              {columns.map(({ header, align }) => (
                <th
                  key={header}
                  scope="col"
                  className={`px-3 py-2.5 whitespace-nowrap ${align === 'right' ? 'text-right' : 'text-left'}`}
                >
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.items.map((row) => (
              <tr key={rowKey(row)} className="border-t border-active hover:bg-page">
                {columns.map(({ header, cell, align, wide }) => (
                  <td
                    key={header}
                    className={`px-3 py-2 align-top ${align === 'right' ? 'text-right tabular-nums' : ''} ${
                      wide ? 'min-w-64 break-words' : 'whitespace-nowrap'
                    }`}
                  >
                    {cell(row) ?? '–'}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )
  }

  return (
    <div>
      <fieldset className="mb-4">
        <legend className="mb-1 text-xs font-bold">{dateLabel}</legend>
        <div className="flex flex-wrap items-end gap-2">
          <DateField
            label="From"
            value={dates.from}
            errorId={dateError && errorId}
            onChange={(from) => changeDates({ ...dates, from })}
          />
          <DateField
            label="To"
            value={dates.to}
            errorId={dateError && errorId}
            onChange={(to) => changeDates({ ...dates, to })}
          />
          <button
            type="button"
            onClick={() => changeDates(NO_DATES)}
            className="flex h-10 items-center gap-2 rounded-lg px-3 font-bold hover:bg-active"
          >
            <RotateCcw aria-hidden className="size-4" />
            Clear
          </button>
        </div>
        {dateError && (
          <p id={errorId} role="alert" className="mt-2 text-xs text-danger">
            {dateError}
          </p>
        )}
      </fieldset>
      <div
        aria-busy={loading}
        className="overflow-hidden rounded-xl border border-line bg-white"
      >
        <div className={loading && data ? 'opacity-50' : ''}>{content}</div>
        {data && !error && (
          <Pager
            pagination={data.pagination}
            page={query.page}
            count={query.count}
            loading={loading}
            onPage={(page) => setQuery({ ...query, page })}
            onCount={(count) => setQuery({ ...query, count, page: 1 })}
          />
        )}
      </div>
    </div>
  )
}
