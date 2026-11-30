import { TriangleAlert } from 'lucide-react'

export interface KpiCardProps {
  title: string
  value: string
  detail: string
  /** Replaces the detail and marks the card as needing attention. */
  badge?: string
}

export function KpiCard({ title, value, detail, badge }: KpiCardProps) {
  return (
    <article className="rounded-xl border border-line bg-white p-5">
      <h2 className="text-[13px] text-muted">{title}</h2>
      <p className="my-1 text-[21px] font-bold break-words">{value}</p>
      {badge ? (
        <p className="inline-flex items-center gap-1 rounded-full bg-warning-bg px-2 py-0.5 text-xs text-warning">
          <TriangleAlert aria-hidden className="size-3.5 shrink-0" />
          {badge}
        </p>
      ) : (
        <p className="text-xs text-muted">{detail}</p>
      )}
    </article>
  )
}
