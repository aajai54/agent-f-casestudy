import { Suspense } from 'react'
import { Outlet } from 'react-router-dom'
import type { User } from '../../types/api'
import { Skeleton } from '../ui/Skeleton'
import { Header } from './Header'
import { Sidebar } from './Sidebar'

export function AppShell({ user }: { user: User }) {
  return (
    <>
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-30 focus:bg-white focus:p-3"
      >
        Skip to content
      </a>
      <Header user={user} />
      <Sidebar />
      <main
        id="content"
        tabIndex={-1}
        className="mx-auto max-w-[1480px] p-4 pb-24 outline-none sm:p-6 sm:pl-26"
      >
        <Suspense fallback={<Skeleton className="h-96" />}>
          <Outlet />
        </Suspense>
      </main>
    </>
  )
}
