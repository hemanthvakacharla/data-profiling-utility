import { health, lamlogSummary } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { useAuth } from '../state/auth'
import {
  Card,
  ErrorState,
  LinkButton,
  PageHeader,
  Skeleton,
  StatusBadge,
} from '../components/ui'

function LamLogCard() {
  const { data, loading, error, reload } = useAsync(() => lamlogSummary(), [])

  return (
    <Card className="p-5">
      <h2 className="text-sm font-semibold text-[var(--text)]">LamLog operational summary</h2>
      {loading ? (
        <div className="mt-4 flex gap-3">
          <Skeleton className="h-16 w-24" />
          <Skeleton className="h-16 w-24" />
        </div>
      ) : error ? (
        <div className="mt-3">
          <ErrorState message={error.message} correlationId={error.correlationId} onRetry={reload} />
        </div>
      ) : data && !data.availability.available ? (
        <p className="mt-3 text-sm text-[var(--warn)]">LamLog is currently unavailable</p>
      ) : data ? (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <div className="rounded-md border border-[var(--border)] p-3">
              <div className="text-2xl font-semibold text-[var(--danger)]">{data.errors}</div>
              <div className="text-xs text-[var(--text-muted)]">Errors</div>
            </div>
            <div className="rounded-md border border-[var(--border)] p-3">
              <div className="text-2xl font-semibold text-[var(--warn)]">{data.warnings}</div>
              <div className="text-xs text-[var(--text-muted)]">Warnings</div>
            </div>
          </div>
          {data.top_error_categories.length ? (
            <div className="mt-4">
              <p className="text-xs font-medium text-[var(--text-muted)]">Top error categories</p>
              <ul className="mt-1 space-y-1">
                {data.top_error_categories.map((c, i) => (
                  <li key={i} className="flex justify-between text-sm text-[var(--text)]">
                    <span>{c.error_category ?? 'Uncategorized'}</span>
                    <span className="text-[var(--text-muted)]">{c.count}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <div className="mt-4">
            <LinkButton to="/lamlog" variant="secondary">View LamLog</LinkButton>
          </div>
        </>
      ) : null}
    </Card>
  )
}

function HealthLine() {
  const { data, loading, error } = useAsync(() => health(), [])
  if (loading) return <Skeleton className="h-5 w-64" />
  if (error) return <span className="text-sm text-[var(--text-muted)]">System health unavailable</span>
  if (!data) return null
  const ok = data.status === 'ok'
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm text-[var(--text-muted)]">
      <StatusBadge severity={ok ? 'ok' : 'danger'} label={ok ? 'Healthy' : 'Degraded'} />
      <span>
        {data.app} v{data.version} · {data.environment}
      </span>
      <StatusBadge
        severity={data.lamlog.available ? 'ok' : 'warn'}
        label={data.lamlog.available ? 'LamLog online' : 'LamLog unavailable'}
      />
    </div>
  )
}

export default function Home() {
  const { status } = useAuth()
  const name = status?.user?.display_name ?? 'there'

  return (
    <>
      <PageHeader
        title={`Welcome, ${name}`}
        description="Start a new connection or review recent operational activity."
        breadcrumb={[{ label: 'Home' }]}
      />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-[var(--text)]">Get started</h2>
          <p className="mt-1 text-sm text-[var(--text-muted)]">
            Connect to an approved SQL Server instance, select a database, and explore its schema
            objects to prepare for profiling.
          </p>
          <div className="mt-4">
            <LinkButton to="/connect">Start New Connection</LinkButton>
          </div>
          <div className="mt-6 border-t border-[var(--border)] pt-4">
            <HealthLine />
          </div>
        </Card>

        <LamLogCard />
      </div>
    </>
  )
}
