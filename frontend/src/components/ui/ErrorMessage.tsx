import { TriangleAlert } from 'lucide-react'

interface Props {
  message: string
  onRetry: () => void
}

export function ErrorMessage({ message, onRetry }: Props) {
  return (
    <div
      role="alert"
      className="flex min-h-40 flex-col items-center justify-center gap-2 text-center"
    >
      <TriangleAlert aria-hidden className="size-5 text-danger" />
      <p className="text-xs text-danger">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="min-h-10 rounded-lg px-4 font-bold underline"
      >
        Retry
      </button>
    </div>
  )
}
