import type { ReactElement } from 'react'
import {
  ACCOUNT_COLUMNS,
  FX_RATE_COLUMNS,
  INVOICE_COLUMNS,
  PARTNER_COLUMNS,
  TRANSACTION_COLUMNS,
} from '../components/table/columns'
import { DataTable } from '../components/table/DataTable'
import { Tabs, type TabItem } from '../components/ui/Tabs'
import { useTab } from '../hooks/useTab'
import * as records from '../services/records'

// Each table has its own key, so switching tabs resets page and filter.
const TABS: (TabItem & { table: ReactElement })[] = [
  {
    id: 'partners',
    label: 'Partners',
    table: (
      <DataTable
        key="partners"
        label="Partners"
        dateLabel="Created"
        columns={PARTNER_COLUMNS}
        load={records.getPartners}
        rowKey={(row) => row.partner_no}
      />
    ),
  },
  {
    id: 'invoices',
    label: 'Invoices',
    table: (
      <DataTable
        key="invoices"
        label="Invoices"
        dateLabel="Invoice date"
        columns={INVOICE_COLUMNS}
        load={records.getInvoices}
        rowKey={(row) => row.invoice_no}
      />
    ),
  },
  {
    id: 'transactions',
    label: 'Transactions',
    table: (
      <DataTable
        key="transactions"
        label="Transactions"
        dateLabel="Booking date"
        columns={TRANSACTION_COLUMNS}
        load={records.getBankTransactions}
        rowKey={(row) => row.id}
      />
    ),
  },
  {
    id: 'forex-rates',
    label: 'Forex Rate',
    table: (
      <DataTable
        key="forex-rates"
        label="Forex rates"
        dateLabel="Rate date"
        columns={FX_RATE_COLUMNS}
        load={records.getFxRates}
        rowKey={(row) => row.id}
      />
    ),
  },
  {
    id: 'accounts',
    label: 'Chart of Accounts',
    table: (
      <DataTable
        key="accounts"
        label="Chart of accounts"
        dateLabel="Imported (UTC day)"
        columns={ACCOUNT_COLUMNS}
        load={records.getChartOfAccounts}
        rowKey={(row) => row.account_code}
      />
    ),
  },
]

export default function DataPage() {
  const { active, setActive } = useTab(TABS)
  return (
    <>
      <h1 className="mb-4 text-xl font-bold">Data</h1>
      <Tabs label="Data" items={TABS} active={active} onChange={setActive}>
        {TABS.find(({ id }) => id === active)?.table}
      </Tabs>
    </>
  )
}
