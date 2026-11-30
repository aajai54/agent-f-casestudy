import { useMemo } from 'react'
import { IMPORT_ERROR_COLUMNS, importRunColumns } from '../components/table/columns'
import { DataTable } from '../components/table/DataTable'
import { Tabs } from '../components/ui/Tabs'
import { useTab } from '../hooks/useTab'
import { getImportHistory, importErrors } from '../services/records'

const TABS = [
  { id: 'history', label: 'Import History' },
  { id: 'errors', label: 'Import Errors' },
]

export default function HistoryPage() {
  const { active, setActive, params, setParams } = useTab(TABS)
  const runId = params.get('run')
  const loadErrors = useMemo(() => importErrors(runId), [runId])

  return (
    <>
      <h1 className="mb-4 text-xl font-bold">History</h1>
      <Tabs label="History" items={TABS} active={active} onChange={setActive}>
        {active === 'history' ? (
          <DataTable
            key="history"
            label="Import history"
            dateLabel="Started (UTC day)"
            columns={importRunColumns((run) => setParams({ tab: 'errors', run: run.id }))}
            load={getImportHistory}
            rowKey={(row) => row.id}
          />
        ) : (
          <>
            {runId && (
              <p className="mb-4 flex flex-wrap items-center gap-x-4 rounded-lg bg-active px-4 py-2 text-xs">
                <span className="break-all">Only errors of import run {runId}</span>
                <button
                  type="button"
                  onClick={() => setActive('errors')}
                  className="min-h-8 font-bold underline"
                >
                  Show all errors
                </button>
              </p>
            )}
            <DataTable
              key={`errors-${runId}`}
              label="Import errors"
              dateLabel="Recorded (UTC day)"
              columns={IMPORT_ERROR_COLUMNS}
              load={loadErrors}
              rowKey={(row) => row.id}
            />
          </>
        )}
      </Tabs>
    </>
  )
}
