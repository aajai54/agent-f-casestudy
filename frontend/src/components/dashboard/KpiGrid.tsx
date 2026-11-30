import type { ApiState } from '../../hooks/useApi'
import type { DashboardSummary, Money } from '../../types/api'
import { NOT_AVAILABLE, formatCount, formatDate, formatMoney } from '../../utils/format'
import { ErrorMessage } from '../ui/ErrorMessage'
import { Skeleton } from '../ui/Skeleton'
import { KpiCard, type KpiCardProps } from './KpiCard'

const KPI_COUNT = 7
const GRID = 'grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4'

function toCards({ metrics, period }: DashboardSummary): KpiCardProps[] {
  const reportingDate = formatDate(period.reporting_date)
  const asOf = `As of ${reportingDate}`
  // The backend sends null if a needed rate is missing.
  const detail = (amount: Money | null, text: string) =>
    amount == null ? 'An exchange rate is missing' : text
  // Balances deduct overpayments, so they can be negative, which is not overdue.
  const overdue = (amount: Money | null) =>
    Number(amount) > 0 ? `Past due as of ${reportingDate}` : undefined
  return [
    {
      title: 'Total invoiced',
      value: formatMoney(metrics.total_invoiced_eur),
      detail: detail(
        metrics.total_invoiced_eur,
        `${formatCount(metrics.total_invoices)} documents, minus credit notes`,
      ),
    },
    {
      title: 'Total receivables',
      value: formatMoney(metrics.total_receivables),
      detail: detail(metrics.total_receivables, 'Invoiced to customers in the period'),
    },
    {
      title: 'Outstanding receivables',
      value: formatMoney(metrics.outstanding_receivables_eur),
      detail: detail(metrics.outstanding_receivables_eur, asOf),
    },
    {
      title: 'Outstanding payables',
      value: formatMoney(metrics.outstanding_payables_eur),
      detail: detail(metrics.outstanding_payables_eur, asOf),
    },
    {
      title: 'Overdue receivables',
      value: formatMoney(metrics.overdue_receivables_eur),
      detail: detail(metrics.overdue_receivables_eur, asOf),
      badge: overdue(metrics.overdue_receivables_eur),
    },
    {
      title: 'Overdue payables',
      value: formatMoney(metrics.overdue_payables_eur),
      detail: detail(metrics.overdue_payables_eur, asOf),
      badge: overdue(metrics.overdue_payables_eur),
    },
    {
      title: 'Unmatched transactions',
      // The backend sends a placeholder 0, which must not look like a result.
      value: NOT_AVAILABLE,
      detail: 'Not calculated yet',
    },
  ]
}

export function KpiGrid({ data, error, loading, reload }: ApiState<DashboardSummary>) {
  let content
  if (error) {
    content = <ErrorMessage message={`KPIs: ${error}`} onRetry={reload} />
  } else if (!data) {
    content = (
      <div className={GRID}>
        {Array.from({ length: KPI_COUNT }, (_, index) => (
          <Skeleton key={index} className="h-32" />
        ))}
      </div>
    )
  } else {
    content = (
      <div className={loading ? 'opacity-50' : ''}>
        <div className={GRID}>
          {toCards(data).map((card) => (
            <KpiCard key={card.title} {...card} />
          ))}
        </div>
      </div>
    )
  }
  return (
    <section aria-label="Key figures" aria-busy={loading} className="mb-6">
      {content}
    </section>
  )
}
