import { LoaderCircle } from 'lucide-react'

export function FullScreenLoader() {
  return (
    <div role="status" className="flex min-h-dvh flex-col items-center justify-center gap-4">
      <LoaderCircle aria-hidden className="size-10 animate-spin text-slate" />
      <span>Loading…</span>
    </div>
  )
}
