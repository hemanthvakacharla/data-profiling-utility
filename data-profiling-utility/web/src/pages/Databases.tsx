import { useMemo, useState } from 'react'
import { listDatabases } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { useApp } from '../state/app'
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  LinkButton,
  PageHeader,
  SearchInput,
  Skeleton,
  StatusBadge,
} from '../components/ui'

export default function Databases() {
  const { server, database, setDatabase } = useApp()
  const [query, setQuery] = useState('')

  const { data, loading, error, reload } = useAsync(
    () => (server ? listDatabases(server) : Promise.resolve({ databases: [] })),
    [server],
  )

  const filtered = useMemo(() => {
    const list = data?.databases ?? []
    const q = query.trim().toLowerCase()
    return q ? list.filter((d) => d.name.toLowerCase().includes(q)) : list
  }, [data, query])

  if (!server) {
    return (
      <>
        <PageHeader title="Databases" breadcrumb={[{ label: 'Home', to: '/' }, { label: 'Databases' }]} />
        <EmptyState
          title="No server connected"
          description="Test a connection to a SQL Server instance first, then return here to select a database."
          action={<LinkButton to="/connect">Start New Connection</LinkButton>}
        />
      </>
    )
  }

  return (
    <>
      <PageHeader
        title="Databases"
        description={`Databases on ${server}`}
        breadcrumb={[{ label: 'Home', to: '/' }, { label: 'Databases' }]}
        actions={
          <>
            <Button variant="secondary" onClick={reload}>Refresh</Button>
            {database ? <LinkButton to="/objects">Continue to Objects →</LinkButton> : null}
          </>
        }
      />

      <div className="mb-4 max-w-sm">
        <SearchInput value={query} onChange={setQuery} ariaLabel="Search databases" placeholder="Search databases…" />
      </div>

      {loading ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-24" />)}
        </div>
      ) : error ? (
        <ErrorState message={error.message} correlationId={error.correlationId} onRetry={reload} />
      ) : filtered.length === 0 ? (
        <EmptyState title="No databases found" description="No databases matched, or none are accessible on this server." />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((db) => {
            const selected = db.name === database
            return (
              <Card
                key={db.name}
                className={`p-4 ${db.accessible ? '' : 'opacity-60'} ${selected ? 'border-[var(--focus)] ring-1 ring-[var(--focus)]' : ''}`}
              >
                <div className="flex items-start justify-between gap-2">
                  <h3 className="truncate font-medium text-[var(--text)]" title={db.name}>{db.name}</h3>
                  {db.read_only ? <StatusBadge severity="warn" label="Read-only" /> : null}
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <StatusBadge
                    severity={db.accessible ? 'ok' : 'neutral'}
                    label={db.status ?? (db.accessible ? 'Online' : 'No access')}
                  />
                </div>
                <div className="mt-4">
                  <Button
                    variant={selected ? 'primary' : 'secondary'}
                    disabled={!db.accessible}
                    onClick={() => setDatabase(db.name)}
                    className="w-full"
                  >
                    {selected ? 'Selected' : 'Select'}
                  </Button>
                </div>
              </Card>
            )
          })}
        </div>
      )}
    </>
  )
}
