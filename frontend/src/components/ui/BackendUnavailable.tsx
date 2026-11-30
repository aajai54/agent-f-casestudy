import { ServerOff } from 'lucide-react'

export function BackendUnavailable({ onRetry }: { onRetry: () => void }) {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-4 p-6 text-center">
      <ServerOff aria-hidden className="size-12 text-slate" />
      <h1 role="alert" className="text-xl font-bold">
        No response from backend
      </h1>
      <button
        type="button"
        onClick={onRetry}
        className="min-h-11 rounded-lg bg-charcoal px-6 font-bold text-white"
      >
        Retry
      </button>
    </main>
  )
}
