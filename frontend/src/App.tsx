import { lazy } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/AppShell'
import { BackendUnavailable } from './components/ui/BackendUnavailable'
import { FullScreenLoader } from './components/ui/FullScreenLoader'
import { useApi } from './hooks/useApi'
import { getCurrentUser } from './services/api'

const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const DataPage = lazy(() => import('./pages/DataPage'))
const HistoryPage = lazy(() => import('./pages/HistoryPage'))

/** Nothing else is rendered or requested until the backend has returned the user. */
export default function App() {
  const { data: user, loading, reload } = useApi(getCurrentUser)

  if (loading) return <FullScreenLoader />
  if (!user) return <BackendUnavailable onRetry={reload} />
  return (
    <Routes>
      <Route element={<AppShell user={user} />}>
        <Route index element={<DashboardPage />} />
        <Route path="data" element={<DataPage />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
