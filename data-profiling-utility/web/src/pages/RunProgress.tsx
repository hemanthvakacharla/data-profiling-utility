import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { getRunStatus, ApiError } from '../lib/api'
import type { RunStatus } from '../lib/types'
import {
  Button,
  Card,
  CopyButton,
  ErrorState,
  LinkButton,
  PageHeader,
  Spinner,
  StatusBadge,
} from '../components/ui'

const POLL_MS = 800

function elapsed(started: string | null, completed: string | null): string {
  if (!started) return '—'
  const start = new Date(started).getTime()
  const end = completed ? new Date(completed).getTime() : Date.now()
  const s = Math.max(0, Math.round((end - start) / 1000))
  const m = Math.floor(s / 60)
  return m > 0 ? `${m}m ${s % 60}s` : `${s}s`
}

export default function RunProgress() {
  const { runId = '' } = useParams()
  const nav = useNavigate()
  const [status, setStatus] = useState<RunStatus | null>(null)
  const [error, setError] = useState<{ message: string; correlationId: string } | null>(null)
  const [, force] = useState(0) // ticks the elapsed clock
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => {
    let cancelled = false

    const poll = async () => {
      try {
        const s = await getRunStatus(runId)
        if (cancelled) return
        setStatus(s)
        setError(null)
        if (s.status === 'completed') {
          nav(`/profile/results/${runId}`, { replace: true })
          return
        }
        if (s.status === 'created' || s.status === 'running') {
          timer.current = window.setTimeout(() => void poll(), POLL_MS)
        }
      } catch (e) {
        if (cancelled) return
        if (e instanceof ApiError) setError({ message: e.message, correlationId: e.correlationId })
        else setError({ message: e instanceof Error ? e.message : 'Failed to load run status', correlationId: '' })
      }
    }

    void poll()
    return () => {
      cancelled = true
      if (timer.current) window.clearTimeout(timer.current)
    }
  }, [runId, nav])

  // keep the elapsed time ticking while running
  useEffect(() => {
    if (status && (status.status === 'created' || status.status === 'running')) {
      const t = window.setInterval(() => force((n) => n + 1), 1000)
      return () => window.clearInterval(t)
    }
  }, [status])

  const crumb = [{ label: 'Home', to: '/' }, { label: 'Runs', to: '/runs' }, { label: 'Progress' }]

  if (error && !status) {
    return (
      <>
        <PageHeader title="Profiling Run" breadcrumb={crumb} />
        <ErrorState message={error.message} correlationId={error.correlationId} onRetry={() => window.location.reload()} />
      </>
    )
  }

  if (!status) {
    return (
      <>
        <PageHeader title="Profiling Run" breadcrumb={crumb} />
        <Card className="p-8">
          <Spinner label="Loading run" />
        </Card>
      </>
    )
  }

  const failed = status.status === 'failed'
  const pct = Math.max(0, Math.min(100, status.percent))

  return (
    <>
      <PageHeader
        title="Profiling Run"
        description={`${status.server} · ${status.database}`}
        breadcrumb={crumb}
        actions={<Link to="/lamlog" className="text-sm text-[var(--text-muted)] hover:text-[var(--text)] hover:underline">View LamLog for this run →</Link>}
      />

      <Card className="max-w-2xl p-6">
        <div className="flex items-center justify-between gap-3">
          <StatusBadge
            severity={failed ? 'danger' : status.status === 'completed' ? 'ok' : 'info'}
            label={failed ? 'Failed' : status.status === 'completed' ? 'Completed' : status.status === 'running' ? 'Running' : 'Created'}
          />
          <span className="flex items-center gap-1 font-mono text-xs text-[var(--text-muted)]">
            {status.run_id}
            <CopyButton value={status.run_id} label="run ID" />
          </span>
        </div>

        {!failed ? (
          <>
            <div className="mt-5">
              <div className="mb-1 flex items-center justify-between text-sm">
                <span className="text-[var(--text)]">{status.phase || 'Working'}</span>
                <span className="text-[var(--text-muted)]">{pct}%</span>
              </div>
              <div
                className="h-2.5 w-full overflow-hidden rounded-full bg-[var(--surface-2)]"
                role="progressbar"
                aria-valuenow={pct}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label="Profiling progress"
              >
                <div className="h-full rounded-full bg-[var(--primary)] transition-[width] duration-500" style={{ width: `${pct}%` }} />
              </div>
            </div>

            <dl className="mt-5 grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
              <Stat k="Objects" v={`${status.objects_completed} / ${status.objects_total}`} />
              <Stat k="Elapsed" v={elapsed(status.started_at, status.completed_at)} />
              <Stat k="Status" v={status.status} />
            </dl>

            {status.status === 'completed' ? (
              <div className="mt-6">
                <LinkButton to={`/profile/results/${status.run_id}`}>View Results →</LinkButton>
              </div>
            ) : (
              <p className="mt-6 text-xs text-[var(--text-muted)]">
                <Spinner label="Profiling in progress" />
              </p>
            )}
          </>
        ) : (
          <div className="mt-5">
            <div className="rounded-md border border-[var(--danger)] bg-[var(--danger-bg)] px-4 py-3">
              <p className="text-sm font-semibold text-[var(--danger)]">The run did not complete</p>
              <p className="mt-1 text-sm text-[var(--text)]">{status.error_message_safe ?? 'The profiling run failed.'}</p>
              {status.correlation_id ? (
                <p className="mt-1 font-mono text-xs text-[var(--text-muted)]">Correlation ID: {status.correlation_id}</p>
              ) : null}
            </div>
            <div className="mt-5">
              <Button onClick={() => nav('/profile/configure')}>Retry configuration</Button>
            </div>
          </div>
        )}
      </Card>
    </>
  )
}

function Stat({ k, v }: { k: string; v: string }) {
  return (
    <div>
      <dt className="text-xs text-[var(--text-muted)]">{k}</dt>
      <dd className="mt-0.5 font-medium text-[var(--text)]">{v}</dd>
    </div>
  )
}
