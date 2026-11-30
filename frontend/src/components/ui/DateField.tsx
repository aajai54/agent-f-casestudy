interface Props {
  label: string
  value: string
  /** Id of the message that describes why the value is invalid. */
  errorId?: string
  onChange: (value: string) => void
}

export function DateField({ label, value, errorId, onChange }: Props) {
  return (
    <label className="text-xs text-muted">
      {label}
      <input
        type="date"
        value={value}
        max="9999-12-31"
        aria-invalid={errorId ? true : undefined}
        aria-describedby={errorId}
        onChange={(event) => onChange(event.target.value)}
        className="mt-1 block h-10 rounded-lg border border-slate bg-white px-2 text-sm text-charcoal"
      />
    </label>
  )
}
