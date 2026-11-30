import { CircleCheck, CircleX, Info, LoaderCircle, TriangleAlert } from 'lucide-react'
import { formatStatus } from '../../utils/format'

type Tone = 'good' | 'warning' | 'bad' | 'neutral' | 'info'

const TONES = {
  good: { icon: CircleCheck, style: 'bg-success-bg text-success' },
  warning: { icon: TriangleAlert, style: 'bg-warning-bg text-warning' },
  bad: { icon: CircleX, style: 'bg-danger-bg text-danger' },
  info: { icon: Info, style: 'bg-active text-charcoal' },
  neutral: { icon: LoaderCircle, style: 'bg-active text-charcoal' },
}

const IMPORT_TONES: Record<string, Tone> = {
  COMPLETED: 'good',
  COMPLETED_WITH_ERRORS: 'warning',
  FAILED: 'bad',
}

function Badge({ tone, text }: { tone: Tone; text: string }) {
  const { icon: Icon, style } = TONES[tone]
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 whitespace-nowrap ${style}`}
    >
      <Icon aria-hidden className="size-3.5 shrink-0" />
      {text}
    </span>
  )
}

export function ImportStatusBadge({ status }: { status: string }) {
  return <Badge tone={IMPORT_TONES[status] ?? 'neutral'} text={formatStatus(status)} />
}

/** Several rows of one invoice, of which the importer kept one. */
const RESOLVED = ['DUPLICATE', 'Added Corrected Data', 'Added Latest Record']

/** The import-errors list also contains warnings and rows settled by a rule. */
export function SeverityBadge({ code }: { code: string }) {
  if (RESOLVED.includes(code)) return <Badge tone="info" text="Resolved" />
  if (code.startsWith('WARNING_')) return <Badge tone="warning" text="Warning" />
  return <Badge tone="bad" text="Error" />
}
