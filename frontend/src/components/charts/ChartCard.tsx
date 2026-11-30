import { useId, useState, type ReactNode } from 'react'
import type { ApiState } from '../../hooks/useApi'
import { ErrorMessage } from '../ui/ErrorMessage'
import { Skeleton } from '../ui/Skeleton'

export interface ChartTable {
  head: string[]
  rows: string[][]
  /** Unique per row; the position if missing. */
  keys?: string[]
  /** Number of leading text columns, aligned left. */
  textColumns?: number
}

interface Props<T> {
  title: string
  subtitle: string | ((data: T) => string)
  state: ApiState<T>
  isEmpty: (data: T) => boolean
  /** Exact values, for readers who cannot use the chart. */
  table: (data: T) => ChartTable
  note?: (data: T) => string | undefined
  className?: string
  /** The chart. Without it, the card always shows the table, without a switch. */
  children?: (data: T) => ReactNode
}

function DataTable({ head, rows, keys, textColumns = 1 }: ChartTable) {
  // Only the last text column, usually a name, may wrap.
  const isText = (column: number) => column < textColumns
  return (
    <div
      className="max-h-96 overflow-auto"
      tabIndex={0}
      role="group"
      aria-label="Table, scrollable"
    >
      <table className="w-full text-xs">
        <thead className="sticky top-0 bg-white shadow-[0_1px_0_var(--color-line)]">
          <tr>
            {head.map((name, index) => (
              <th
                key={name}
                scope="col"
                className={`p-2 ${isText(index) ? 'text-left' : 'text-right'}`}
              >
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={keys?.[rowIndex] ?? rowIndex} className="border-b border-active">
              {row.map((value, index) => (
                <td
                  key={index}
                  className={`p-2 ${isText(index) ? '' : 'text-right tabular-nums'} ${index === textColumns - 1 ? 'min-w-28' : 'whitespace-nowrap'}`}
                >
                  {value}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function ChartCard<T>({
  title,
  subtitle,
  state: { data, error, loading, reload },
  isEmpty,
  table,
  note,
  className = '',
  children,
}: Props<T>) {
  const [showTable, setShowTable] = useState(false)
  const headingId = useId()
  const hasData = !error && data !== undefined && !isEmpty(data)

  let content
  if (error) {
    content = <ErrorMessage message={error} onRetry={reload} />
  } else if (data === undefined) {
    content = <Skeleton className="h-56" />
  } else if (!hasData) {
    content = (
      <p className="flex min-h-40 items-center justify-center text-xs text-muted">
        No data in this period
      </p>
    )
  } else {
    content = children && !showTable ? children(data) : <DataTable {...table(data)} />
  }
  const noteText = hasData ? note?.(data) : undefined
  const subtitleText =
    typeof subtitle === 'string' ? subtitle : data !== undefined ? subtitle(data) : ''

  return (
    <section
      aria-labelledby={headingId}
      aria-busy={loading}
      className={`min-w-0 rounded-xl border border-line bg-white p-5 ${className}`}
    >
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <h2 id={headingId} className="font-bold">
            {title}
          </h2>
          <p className="mt-0.5 text-xs text-muted">{subtitleText}</p>
        </div>
        {hasData && children && (
          <button
            type="button"
            aria-label={`${showTable ? 'Show chart' : 'Show table'}: ${title}`}
            onClick={() => setShowTable(!showTable)}
            className="min-h-8 rounded-lg px-2 text-xs font-bold hover:bg-active"
          >
            {showTable ? 'Chart' : 'Table'}
          </button>
        )}
      </div>
      <div className={loading && data !== undefined ? 'opacity-50' : ''}>{content}</div>
      {noteText && <p className="mt-3 text-xs text-warning">{noteText}</p>}
    </section>
  )
}
