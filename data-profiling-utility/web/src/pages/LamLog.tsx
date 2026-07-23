import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { queryLamLog, ApiError } from '../lib/api'
import type { LamLogEvent, LamLogFilters, LamLogQueryResult } from '../lib/types'
import {
  Button,
  Card,
  CopyButton,
  EmptyState,
  ErrorState,
  Input,
  PageHeader,
  Select,
  Spinner,
  StatusBadge,
  Toggle,
} from '../components/ui'

const LEVELS = ['DEBUG', 'INFORMATION', 'WARNING', 'ERROR', 'CRITICAL']
const PAGE_SIZE = 50

function levelSeverity(level: string): 'neutral' | 'info' | 'warn' | 'danger' {
  switch (level.toUpperCase()) {
    case 'CRITICAL':
    case 'ERROR':
      return 'danger'
    case 'WARNING':
      return 'warn'
    case 'INFORMATION':
      return 'info'
    default:
      return 'neutral'
  }
}

function EventRow({ ev }: { ev: LamLogEvent }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <tr
        className="cursor-pointer border-t border-[var(--border)] align-top hover:bg-[var(--surface-2)]"
        onClick={() => setOpen((o) => !o)}
      >
        <td className="px-3 py-2 text-xs text-[var(--text-muted)]">
          <span aria-hidden className="mr-1 inline-block">{open ? '▾' : '▸'}</span>
        </td>
        <td className="whitespace-nowrap px-2 py-2 font-mono text-xs text-[var(--text-muted)]">{ev.timestamp_utc}</td>
        <td className="px-2 py-2">
          <StatusBadge severity={levelSeverity(ev.level)} label={ev.level} />
        </td>
        <td className="px-2 py-2 text-[var(--text)]">{ev.event_type}</td>
        <td className="px-2 py-2 text-[var(--text-muted)]">{ev.operation}</td>
        <td className="px-2 py-2 text-xs text-[var(--text-muted)]">
          {ev.server ? ev.server : '—'}
          {ev.database ? ` / ${ev.database}` : ''}
        </td>
        <td className="px-2 py-2">{ev.status ? <span className="text-xs text-[var(--text)]">{ev.status}</span> : '—'}</td>
        <td className="px-2 py-2">
          {ev.correlation_id ? (
            <span className="flex items-center gap-1">
              <span className="font-mono text-xs text-[var(--text-muted)]">{ev.correlation_id.slice(0, 8)}…</span>
              <CopyButton value={ev.correlation_id} label="correlation ID" />
            </span>
          ) : (
            '—'
          )}
        </td>
      </tr>
      {open ? (
        <tr className="border-t border-[var(--border)] bg-[var(--surface-2)]">
          <td colSpan={8} className="px-6 py-4">
            <dl className="grid grid-cols-1 gap-x-8 gap-y-1 text-xs sm:grid-cols-2 lg:grid-cols-3">
              {Object.entries(ev)
                .filter(([k]) => k !== 'extra')
                .map(([k, v]) => (
                  <div key={k} className="flex gap-2">
                    <dt className="min-w-[9rem] text-[var(--text-muted)]">{k}</dt>
                    <dd className="break-all text-[var(--text)]">{v == null ? '—' : String(v)}</dd>
                  </div>
                ))}
            </dl>
            {ev.extra && Object.keys(ev.extra).length ? (
              <div className="mt-3">
                <p className="mb-1 text-xs font-medium text-[var(--text-muted)]">extra</p>
                <pre className="overflow-x-auto rounded-md border border-[var(--border)] bg-[var(--surface)] p-3 text-xs text-[var(--text)]">
                  {JSON.stringify(ev.extra, null, 2)}
                </pre>
              </div>
            ) : null}
          </td>
        </tr>
      ) : null}
    </>
  )
}

export default function LamLog() {
  const [filters, setFilters] = useState<LamLogFilters>({})
  const [offset, setOffset] = useState(0)
  const [autoRefresh, setAutoRefresh] = useState(false)

  const [result, setResult] = useState<LamLogQueryResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<{ message: string; correlationId: string } | null>(null)
  const seq = useRef(0)

  const activeFilters = useMemo<LamLogFilters>(
    () => ({ ...filters, limit: PAGE_SIZE, offset }),
    [filters, offset],
  )

  const load = useCallback(async () => {
    const myseq = ++seq.current
    setLoading(true)
    setError(null)
    try {
      const r = await queryLamLog(activeFilters)
      if (myseq === seq.current) setResult(r)
    } catch (e) {
      if (myseq !== seq.current) return
      if (e instanceof ApiError) setError({ message: e.message, correlationId: e.correlationId })
      else setError({ message: e instanceof Error ? e.message : 'Query failed', correlationId: '' })
    } finally {
      if (myseq === seq.current) setLoading(false)
    }
  }, [activeFilters])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!autoRefresh) return
    const t = window.setInterval(() => void load(), 5000)
    return () => window.clearInterval(t)
  }, [autoRefresh, load])

  const setFilter = (k: keyof LamLogFilters, v: string) => {
    setOffset(0)
    setFilters((f) => ({ ...f, [k]: v || undefined }))
  }

  // newest-first
  const events = useMemo(
    () => [...(result?.events ?? [])].sort((a, b) => b.timestamp_utc.localeCompare(a.timestamp_utc)),
    [result],
  )
  const unavailable = result && !result.availability.available

  return (
    <>
      <PageHeader
        title="LamLog"
        description="Search structured operational events across the Data Profiling Utility."
        breadcrumb={[{ label: 'Home', to: '/' }, { label: 'LamLog' }]}
        actions={
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 text-sm text-[var(--text-muted)]">
              <Toggle checked={autoRefresh} onChange={setAutoRefresh} label="Auto-refresh every 5 seconds" />
              Auto-refresh
            </label>
            <Button variant="secondary" onClick={() => void load()}>Refresh</Button>
          </div>
        }
      />

      <Card className="mb-4 p-4">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          <label className="flex flex-col gap-1 text-xs text-[var(--text-muted)]">
            Level
            <Select value={filters.level ?? ''} onChange={(e) => setFilter('level', e.target.value)} aria-label="Filter by level">
              <option value="">All levels</option>
              {LEVELS.map((l) => <option key={l} value={l}>{l}</option>)}
            </Select>
          </label>
          <label className="flex flex-col gap-1 text-xs text-[var(--text-muted)]">
            Event type
            <Input value={filters.event_type ?? ''} onChange={(e) => setFilter('event_type', e.target.value)} placeholder="e.g. AUTH_SUCCEEDED" />
          </label>
          <label className="flex flex-col gap-1 text-xs text-[var(--text-muted)]">
            Correlation ID
            <Input value={filters.correlation_id_filter ?? ''} onChange={(e) => setFilter('correlation_id_filter', e.target.value)} placeholder="Correlation ID" />
          </label>
          <label className="flex flex-col gap-1 text-xs text-[var(--text-muted)]">
            Server
            <Input value={filters.server ?? ''} onChange={(e) => setFilter('server', e.target.value)} placeholder="Server" />
          </label>
          <label className="flex flex-col gap-1 text-xs text-[var(--text-muted)]">
            Database
            <Input value={filters.database ?? ''} onChange={(e) => setFilter('database', e.target.value)} placeholder="Database" />
          </label>
          <label className="flex flex-col gap-1 text-xs text-[var(--text-muted)]">
            Status
            <Input value={filters.status ?? ''} onChange={(e) => setFilter('status', e.target.value)} placeholder="Status" />
          </label>
          <label className="flex flex-col gap-1 text-xs text-[var(--text-muted)] sm:col-span-2">
            Free text
            <Input value={filters.text ?? ''} onChange={(e) => setFilter('text', e.target.value)} placeholder="Search message text…" />
          </label>
        </div>
      </Card>

      {unavailable ? (
        <EmptyState title="LamLog is currently unavailable" description="Event data cannot be retrieved right now. Try again shortly." />
      ) : error ? (
        <ErrorState message={error.message} correlationId={error.correlationId} onRetry={() => void load()} />
      ) : (
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-2 text-sm text-[var(--text-muted)]">
            <span>{loading ? <Spinner label="Loading events" /> : `${result?.count ?? 0} events on this page`}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-[var(--text-muted)]">
                  <th className="w-8 px-3 py-2"></th>
                  <th className="px-2 py-2 font-medium">Timestamp (UTC)</th>
                  <th className="px-2 py-2 font-medium">Level</th>
                  <th className="px-2 py-2 font-medium">Event type</th>
                  <th className="px-2 py-2 font-medium">Operation</th>
                  <th className="px-2 py-2 font-medium">Server / DB</th>
                  <th className="px-2 py-2 font-medium">Status</th>
                  <th className="px-2 py-2 font-medium">Correlation</th>
                </tr>
              </thead>
              <tbody>
                {events.map((ev, i) => <EventRow key={`${ev.correlation_id ?? ''}-${ev.timestamp_utc}-${i}`} ev={ev} />)}
              </tbody>
            </table>
          </div>
          {!loading && events.length === 0 ? (
            <div className="px-4 py-10 text-center text-sm text-[var(--text-muted)]">No events match the current filters.</div>
          ) : null}
          <div className="flex items-center justify-between border-t border-[var(--border)] px-4 py-2 text-sm">
            <span className="text-[var(--text-muted)]">
              Showing {events.length ? offset + 1 : 0}–{offset + events.length}
            </span>
            <div className="flex gap-2">
              <Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
                Previous
              </Button>
              <Button
                variant="secondary"
                disabled={(result?.count ?? 0) < PAGE_SIZE}
                onClick={() => setOffset(offset + PAGE_SIZE)}
              >
                Next
              </Button>
            </div>
          </div>
        </Card>
      )}
    </>
  )
}
