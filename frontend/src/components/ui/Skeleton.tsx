export function Skeleton({ className = '' }: { className?: string }) {
  return (
    <div
      aria-hidden
      data-testid="skeleton"
      className={`animate-pulse rounded-lg bg-active ${className}`}
    />
  )
}
