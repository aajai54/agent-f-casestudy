interface Entry {
  name?: string | number
  value?: unknown
  color?: string
}

interface Props {
  active?: boolean
  label?: string | number
  payload?: readonly Entry[]
  format: (value: number) => string
}

export function ChartTooltip({ active, label, payload, format }: Props) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-line bg-white p-3 text-xs shadow-md">
      <p className="mb-1 text-muted">{label}</p>
      {payload.map((entry) => (
        <p key={entry.name} className="flex items-center gap-2">
          <span className="h-0.5 w-3" style={{ background: entry.color }} />
          <strong>{typeof entry.value === 'number' ? format(entry.value) : '–'}</strong>
          <span className="text-muted">{entry.name}</span>
        </p>
      ))}
    </div>
  )
}
