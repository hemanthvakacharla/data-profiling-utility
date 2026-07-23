import { useNavigate } from 'react-router-dom'
import { listRuns } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import type { RunState, RunStatus } from '../lib/types'
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  LinkButton,
  PageHeader,
  Skeleton,
  StatusBadge,
} from '../components/ui'

function runSeverity(s: RunState): 'ok' | 'danger' | 'info' | 'neutral' {
  switch (s) {
    case 'completed':
      return 'ok'
    case 'failed':
      return 'danger'
    case 'running':
      return 'info'
    default:
      return 'neutral'
  }
}

export default function Runs() {
  const nav = useNavigate()
  const { data, loading, error, reload } = useAsync(() => listRuns(), [])

  const go = (r: RunStatus) =>
    nav(r.status === 'completed' ? `/profile/results/${r.run_id}` : `/profile/run/${r.run_id}`)

  return (
    <>
      <PageHeader
        title="Runs"
        description="History of profiling runs, newest first."
        breadcrumb={[{ label: 'Home', to: '/' }, { label: 'Runs' }]}
        actions={<Button variant="secondary" onClick={reload}>Refresh</Button>}
      />

      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-12" />)}
        </div>
      ) : error ? (
        <ErrorState message={error.message} correlationId={error.correlationId} onRetry={reload} />
      ) : (data?.runs.length ?? 0) === 0 ? (
        <EmptyState
          title="No runs yet"
          description="Configure a profiling run from a set of selected objects to get started."
          action={<LinkButton to="/objects">Choose objects</LinkButton>}
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-[var(--text-muted)]">
                  <th className="px-4 py-2 font-medium">Run</th>
                  <th className="px-2 py-2 font-medium">Server / DB</th>
                  <th className="px-2 py-2 font-medium">Status</th>
                  <th className="px-2 py-2 font-medium">Started</th>
                  <th className="px-2 py-2 text-right font-medium">Progress</th>
                  <th className="px-4 py-2"></th>
                </tr>
              </thead>
              <tbody>
                {data?.runs.map((r) => (
                  <tr
                    key={r.run_id}
                    className="cursor-pointer border-t border-[var(--border)] hover:bg-[var(--surface-2)]"
                    onClick={() => go(r)}
                  >
                    <td className="px-4 py-2 font-mono text-xs text-[var(--text-muted)]">{r.run_id}</td>
                    <td className="px-2 py-2 text-[var(--text)]">
                      {r.server}
                      <span className="text-[var(--text-muted)]"> / {r.database}</span>
                    </td>
                    <td className="px-2 py-2">
                      <StatusBadge severity={runSeverity(r.status)} label={r.status} />
                    </td>
                    <td className="whitespace-nowrap px-2 py-2 font-mono text-xs text-[var(--text-muted)]">
                      {r.started_at ?? '—'}
                    </td>
                    <td className="px-2 py-2 text-right text-[var(--text-muted)]">{r.percent}%</td>
                    <td className="px-4 py-2 text-right">
                      <span className="text-xs text-[var(--primary)]">
                        {r.status === 'completed' ? 'View results →' : 'View progress →'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  )
}
