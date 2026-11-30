import { RotateCcw } from 'lucide-react'
import type { DateRange, KpiMetrics } from '../../types/api'
import { formatDate, formatTimestamp } from '../../utils/format'
import { DateField } from '../ui/DateField'

interface Props {
  range: DateRange
  error: string | undefined
  metrics: KpiMetrics | undefined
  loading: boolean
  onChange: (range: DateRange) => void
  onReset: () => void
}

export function FilterBar({ range, error, metrics, loading, onChange, onReset }: Props) {
  const dates = [
    ['Last imported', formatTimestamp(metrics?.last_imported_at)],
    // The latest invoice date in the range, without a time.
    ['Last record', formatDate(metrics?.latest_record_at)],
  ] as const
  return (
    <section
      aria-label="Filters and data status"
      className="mb-6 flex flex-wrap items-end justify-between gap-4"
    >
      <div>
        <div className="flex flex-wrap items-end gap-2">
          {(['from', 'to'] as const).map((key) => (
            <DateField
              key={key}
              label={key === 'from' ? 'From' : 'To'}
              value={range[key]}
              errorId={error && 'range-error'}
              onChange={(value) => onChange({ ...range, [key]: value })}
            />
          ))}
          <button
            type="button"
            onClick={onReset}
            className="flex h-10 items-center gap-2 rounded-lg px-3 font-bold hover:bg-active"
          >
            <RotateCcw aria-hidden className="size-4" />
            Reset
          </button>
        </div>
        {error && (
          <p id="range-error" role="alert" className="mt-2 text-xs text-danger">
            {error}
          </p>
        )}
      </div>
      <dl className="flex flex-wrap gap-x-6 gap-y-2">
        {dates.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-muted">{label}</dt>
            <dd className="font-bold">
              {loading && !metrics ? '…' : value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
