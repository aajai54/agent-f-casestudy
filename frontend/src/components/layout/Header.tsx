import { APP_NAME } from '../../config/app'
import type { User } from '../../types/api'

export function Header({ user }: { user: User }) {
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 bg-charcoal px-4 text-white sm:px-6">
      <span className="text-sm font-bold sm:text-lg">{APP_NAME}</span>
      <div className="min-w-0 text-right leading-tight">
        <div className="truncate text-[13px]">{user.name}</div>
        <div className="truncate text-xs text-line">{user.email}</div>
      </div>
    </header>
  )
}
