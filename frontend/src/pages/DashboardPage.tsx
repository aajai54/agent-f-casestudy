import { useState } from 'react'
import { ChartGrid } from '../components/dashboard/ChartGrid'
import { DashboardDetails } from '../components/dashboard/DashboardDetails'
import { FilterBar } from '../components/dashboard/FilterBar'
import { KpiGrid } from '../components/dashboard/KpiGrid'
import { useRangeApi } from '../hooks/useRangeApi'
import { getDashboardSummary } from '../services/api'
import type { DateRange } from '../types/api'
import { defaultRange, rangeError } from '../utils/dates'

export default function DashboardPage() {
  const [input, setInput] = useState(() => defaultRange())
  // The last valid input; an invalid one sends no requests.
  const [range, setRange] = useState(input)
  const summary = useRangeApi(getDashboardSummary, range)

  function change(next: DateRange) {
    setInput(next)
    if (!rangeError(next)) setRange(next)
  }

  return (
    <>
      <h1 className="sr-only">Dashboard</h1>
      <FilterBar
        range={input}
        error={rangeError(input)}
        metrics={summary.data?.metrics}
        loading={summary.loading}
        onChange={change}
        onReset={() => change(defaultRange())}
      />
      <KpiGrid {...summary} />
      <ChartGrid range={range} />
      <DashboardDetails metrics={summary.data?.metrics} />
    </>
  )
}
