import { Database, History, House } from 'lucide-react'
import { NavLink } from 'react-router-dom'

const ITEMS = [
  { to: '/', label: 'Home', icon: House },
  { to: '/data', label: 'Data', icon: Database },
  { to: '/history', label: 'History', icon: History },
]

/** A left sidebar, or a bar at the bottom edge on phones. */
export function Sidebar() {
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-10 flex gap-2 border-t border-line bg-white p-1 sm:top-16 sm:right-auto sm:w-20 sm:flex-col sm:border-t-0 sm:border-r sm:px-2 sm:py-4"
    >
      {ITEMS.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === '/'}
          title={label}
          className={({ isActive }) =>
            `flex flex-1 flex-col items-center gap-1 rounded-lg py-2.5 text-xs sm:flex-none ${
              isActive ? 'bg-active font-bold' : 'text-muted hover:bg-page'
            }`
          }
        >
          <Icon aria-hidden className="size-5" />
          {label}
        </NavLink>
      ))}
    </nav>
  )
}
