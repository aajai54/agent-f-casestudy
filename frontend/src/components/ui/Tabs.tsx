import { useId, useRef, type KeyboardEvent, type ReactNode } from 'react'

export interface TabItem {
  id: string
  label: string
}

interface Props {
  label: string
  items: TabItem[]
  active: string
  onChange: (id: string) => void
  children: ReactNode
}

/** WAI-ARIA tabs: arrow keys, Home and End move between them. */
export function Tabs({ label, items, active, onChange, children }: Props) {
  const baseId = useId()
  const buttons = useRef(new Map<string, HTMLButtonElement>())

  function onKeyDown(event: KeyboardEvent) {
    const current = items.findIndex(({ id }) => id === active)
    const targets: Record<string, number> = {
      ArrowRight: (current + 1) % items.length,
      ArrowLeft: (current - 1 + items.length) % items.length,
      Home: 0,
      End: items.length - 1,
    }
    if (!(event.key in targets)) return
    event.preventDefault()
    const { id } = items[targets[event.key]]
    onChange(id)
    buttons.current.get(id)?.focus()
  }

  return (
    <>
      <div
        role="tablist"
        aria-label={label}
        onKeyDown={onKeyDown}
        className="mb-4 flex overflow-x-auto border-b border-line p-1 pb-0"
      >
        {items.map(({ id, label: text }) => (
          <button
            key={id}
            ref={(element) => {
              if (element) buttons.current.set(id, element)
              else buttons.current.delete(id)
            }}
            type="button"
            role="tab"
            id={`${baseId}-${id}`}
            aria-selected={id === active}
            aria-controls={`${baseId}-panel`}
            tabIndex={id === active ? 0 : -1}
            onClick={() => onChange(id)}
            className={`min-h-11 shrink-0 border-b-3 px-4 whitespace-nowrap ${
              id === active
                ? 'border-charcoal font-bold'
                : 'border-transparent text-muted hover:bg-active'
            }`}
          >
            {text}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${baseId}-panel`} aria-labelledby={`${baseId}-${active}`}>
        {children}
      </div>
    </>
  )
}
