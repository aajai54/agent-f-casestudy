import type { ReactNode } from 'react'
import type { KpiMetrics } from '../../types/api'
import { formatCount, formatDate } from '../../utils/format'

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-h-24 rounded-lg border border-dashed border-slate p-4 text-xs">
      <h3 className="mb-2 text-sm font-bold">{title}</h3>
      {children}
    </div>
  )
}

function Values({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted">{label}</dt>
          <dd className="text-right">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

/** Add future detail widgets as further panels. */
export function DashboardDetails({ metrics }: { metrics: KpiMetrics | undefined }) {
  return (
    <section
      aria-labelledby="details-heading"
      className="mt-6 rounded-xl border border-line bg-white p-5"
    >
      <h2 id="details-heading" className="mb-4 text-base font-bold">
        Dashboard Details
      </h2>
      <div className="grid gap-4 lg:grid-cols-3">
        <Panel title="Data quality">
          <Values
            rows={[
              ['Import errors, all imports', formatCount(metrics?.import_errors)],
            ]}
          />
        </Panel>
        <Panel title="Latest records">
          <Values
            rows={[
              ['Invoice in the period', formatDate(metrics?.latest_record_at)],
            ]}
          />
        </Panel>
        <Panel title="Reserved">
          <p className="text-muted">Space for a future widget.</p>
        </Panel>
      </div>
    </section>
  )
}
