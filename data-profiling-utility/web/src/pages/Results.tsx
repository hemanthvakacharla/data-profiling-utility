import { useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getRunResults } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import type { ColumnResult, PrivacyRisk, RunResults } from '../lib/types'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  PageHeader,
  SearchInput,
  Select,
  Skeleton,
  StatusBadge,
} from '../components/ui'

const CONFIRMED_THRESHOLD = 50
const RISK_ORDER: PrivacyRisk[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'INFORMATIONAL']

type Severity = 'neutral' | 'info' | 'ok' | 'warn' | 'danger'

function riskSeverity(risk: string): Severity {
  switch (risk) {
    case 'CRITICAL':
    case 'HIGH':
      return 'danger'
    case 'MEDIUM':
      return 'warn'
    case 'LOW':
      return 'info'
    default:
      return 'neutral'
  }
}

const fqn = (c: ColumnResult) => `${c.schema_name}.${c.table_name}.${c.column_name}`

type Tab = 'overview' | 'columns' | 'sensitive' | 'findings'

export default function Results() {
  const { runId = '' } = useParams()
  const { data, loading, error, reload } = useAsync(() => getRunResults(runId), [runId])
  const [tab, setTab] = useState<Tab>('overview')

  const crumb = [{ label: 'Home', to: '/' }, { label: 'Runs', to: '/runs' }, { label: 'Results' }]

  if (loading) {
    return (
      <>
        <PageHeader title="Results" breadcrumb={crumb} />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24" />)}
        </div>
      </>
    )
  }
  if (error) {
    return (
      <>
        <PageHeader title="Results" breadcrumb={crumb} />
        <ErrorState message={error.message} correlationId={error.correlationId} onRetry={reload} />
      </>
    )
  }
  if (!data) return null

  const download = () => {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `profiling-results-${data.run_id}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  const tabs: { id: Tab; label: string }[] = [
    { id: 'overview', label: 'Overview' },
    { id: 'columns', label: 'Columns' },
    { id: 'sensitive', label: 'Sensitive Data' },
    { id: 'findings', label: 'Findings' },
  ]

  return (
    <>
      <PageHeader
        title="Results"
        description={`Run ${data.run_id}`}
        breadcrumb={crumb}
        actions={<Button variant="secondary" onClick={download}>Download results (JSON)</Button>}
      />

      <div className="mb-5 flex gap-1 border-b border-[var(--border)]" role="tablist" aria-label="Results sections">
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
              tab === t.id
                ? 'border-[var(--primary)] text-[var(--text)]'
                : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text)]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'overview' ? <Overview data={data} /> : null}
      {tab === 'columns' ? <ColumnsTab columns={data.columns} /> : null}
      {tab === 'sensitive' ? <SensitiveTab columns={data.columns} /> : null}
      {tab === 'findings' ? <FindingsTab data={data} /> : null}
    </>
  )
}

function StatCard({ label, value, highlight }: { label: string; value: number; highlight?: boolean }) {
  return (
    <Card className={`p-5 ${highlight ? 'border-[var(--warn)]' : ''}`}>
      <p className="text-xs text-[var(--text-muted)]">{label}</p>
      <p className={`mt-1 text-2xl font-semibold ${highlight ? 'text-[var(--warn)]' : 'text-[var(--text)]'}`}>
        {value.toLocaleString()}
      </p>
    </Card>
  )
}

function Breakdown({ title, data, colorByRisk }: { title: string; data: Record<string, number>; colorByRisk?: boolean }) {
  const entries = Object.entries(data)
  const total = entries.reduce((s, [, n]) => s + n, 0) || 1
  const sorted = colorByRisk
    ? entries.sort((a, b) => RISK_ORDER.indexOf(a[0] as PrivacyRisk) - RISK_ORDER.indexOf(b[0] as PrivacyRisk))
    : entries.sort((a, b) => b[1] - a[1])
  return (
    <Card className="p-5">
      <h3 className="mb-3 text-sm font-semibold text-[var(--text)]">{title}</h3>
      {sorted.length === 0 ? (
        <p className="text-sm text-[var(--text-muted)]">No data.</p>
      ) : (
        <ul className="space-y-2.5">
          {sorted.map(([k, n]) => (
            <li key={k}>
              <div className="mb-1 flex items-center justify-between text-sm">
                <span className="flex items-center gap-2 text-[var(--text)]">
                  {colorByRisk ? <StatusBadge severity={riskSeverity(k)} label={k} /> : <span>{k}</span>}
                </span>
                <span className="text-[var(--text-muted)]">{n}</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-2)]">
                <div
                  className={`h-full rounded-full ${colorByRisk ? riskBar(k) : 'bg-[var(--primary)]'}`}
                  style={{ width: `${Math.round((n / total) * 100)}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function riskBar(risk: string): string {
  switch (riskSeverity(risk)) {
    case 'danger':
      return 'bg-[var(--danger)]'
    case 'warn':
      return 'bg-[var(--warn)]'
    case 'info':
      return 'bg-[var(--info)]'
    default:
      return 'bg-[var(--text-muted)]'
  }
}

function Overview({ data }: { data: RunResults }) {
  const s = data.summary
  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Tables profiled" value={s.tables_profiled} />
        <StatCard label="Columns profiled" value={s.columns_profiled} />
        <StatCard label="Rows evaluated" value={s.rows_evaluated} />
        <StatCard label="Sensitive columns" value={s.sensitive_columns} highlight />
      </div>
      <div className="grid gap-3 lg:grid-cols-2">
        <Breakdown title="By privacy risk" data={s.by_risk} colorByRisk />
        <Breakdown title="By classification" data={s.by_classification} />
      </div>
      <Card className="p-5">
        <p className="text-sm text-[var(--text-muted)]">
          Profiling duration: <span className="font-medium text-[var(--text)]">{(s.duration_ms / 1000).toFixed(1)}s</span>
        </p>
      </Card>
    </div>
  )
}

type SortKey = 'name' | 'classification' | 'sensitive' | 'confidence' | 'risk'

function ConfidenceCell({ c }: { c: ColumnResult }) {
  return (
    <span className="flex flex-col">
      <span className="font-medium text-[var(--text)]">{c.confidence_score}</span>
      <span className="text-xs text-[var(--text-muted)]">{c.confidence_band}</span>
    </span>
  )
}

function ColumnsTab({ columns }: { columns: ColumnResult[] }) {
  const [search, setSearch] = useState('')
  const [classFilter, setClassFilter] = useState('all')
  const [confirmedOnly, setConfirmedOnly] = useState(false)
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'risk', dir: 1 })

  const classes = useMemo(
    () => [...new Set(columns.map((c) => c.classification))].sort(),
    [columns],
  )

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase()
    const filtered = columns.filter((c) => {
      if (classFilter !== 'all' && c.classification !== classFilter) return false
      if (confirmedOnly && c.confidence_score < CONFIRMED_THRESHOLD) return false
      if (q && !fqn(c).toLowerCase().includes(q)) return false
      return true
    })
    const cmp = (a: ColumnResult, b: ColumnResult): number => {
      switch (sort.key) {
        case 'name':
          return fqn(a).localeCompare(fqn(b))
        case 'classification':
          return a.classification.localeCompare(b.classification)
        case 'sensitive':
          return a.sensitive_type.localeCompare(b.sensitive_type)
        case 'confidence':
          return a.confidence_score - b.confidence_score
        case 'risk':
          return RISK_ORDER.indexOf(a.privacy_risk_level) - RISK_ORDER.indexOf(b.privacy_risk_level)
      }
    }
    return [...filtered].sort((a, b) => cmp(a, b) * sort.dir)
  }, [columns, search, classFilter, confirmedOnly, sort])

  const th = (key: SortKey, label: string, align: 'left' | 'right' = 'left') => (
    <th className={`px-2 py-2 font-medium ${align === 'right' ? 'text-right' : ''}`}>
      <button
        className="inline-flex items-center gap-1 hover:text-[var(--text)]"
        onClick={() => setSort((s) => (s.key === key ? { key, dir: (s.dir * -1) as 1 | -1 } : { key, dir: 1 }))}
        aria-label={`Sort by ${label}`}
      >
        {label}
        {sort.key === key ? <span aria-hidden>{sort.dir === 1 ? '▲' : '▼'}</span> : null}
      </button>
    </th>
  )

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="w-full max-w-sm">
          <SearchInput value={search} onChange={setSearch} ariaLabel="Search columns" placeholder="Search schema.table.column…" />
        </div>
        <div className="w-48">
          <Select aria-label="Filter by classification" value={classFilter} onChange={(e) => setClassFilter(e.target.value)}>
            <option value="all">All classifications</option>
            {classes.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
        </div>
        <label className="flex items-center gap-2 text-sm text-[var(--text-muted)]">
          <input type="checkbox" checked={confirmedOnly} onChange={(e) => setConfirmedOnly(e.target.checked)} />
          Confirmed only (confidence ≥ {CONFIRMED_THRESHOLD})
        </label>
        <span className="ml-auto text-sm text-[var(--text-muted)]">{rows.length} columns</span>
      </div>

      {rows.length === 0 ? (
        <EmptyState title="No columns match" description="Adjust your search or filters." />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-[var(--text-muted)]">
                  {th('name', 'Column')}
                  <th className="px-2 py-2 font-medium">Type</th>
                  {th('classification', 'Classification')}
                  {th('sensitive', 'Sensitive type')}
                  {th('confidence', 'Confidence')}
                  {th('risk', 'Risk')}
                  <th className="px-2 py-2 font-medium">Evidence</th>
                  <th className="px-2 py-2 font-medium">Recommended action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={fqn(c)} className="border-t border-[var(--border)] align-top hover:bg-[var(--surface-2)]">
                    <td className="px-2 py-2 font-medium text-[var(--text)]">{fqn(c)}</td>
                    <td className="px-2 py-2 text-[var(--text-muted)]">{c.source_data_type}</td>
                    <td className="px-2 py-2 text-[var(--text)]">{c.classification}</td>
                    <td className="px-2 py-2 text-[var(--text)]">{c.sensitive_type}</td>
                    <td className="px-2 py-2"><ConfidenceCell c={c} /></td>
                    <td className="px-2 py-2"><StatusBadge severity={riskSeverity(c.privacy_risk_level)} label={c.privacy_risk_level} /></td>
                    <td className="max-w-xs px-2 py-2 text-xs text-[var(--text-muted)]">{c.evidence_summary}</td>
                    <td className="max-w-xs px-2 py-2 text-xs text-[var(--text-muted)]">{c.recommended_action}</td>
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

function SensitiveTab({ columns }: { columns: ColumnResult[] }) {
  const sensitive = useMemo(
    () => columns.filter((c) => c.confidence_score >= CONFIRMED_THRESHOLD && c.sensitive_type !== 'NONE'),
    [columns],
  )

  return (
    <>
      <div className="mb-4 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-4 py-3 text-xs text-[var(--text-muted)]">
        Automated detection — review before acting. Not a legal determination.
      </div>

      {sensitive.length === 0 ? (
        <EmptyState title="No confirmed sensitive columns" description="No columns met the confirmation threshold for sensitive data." />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {sensitive.map((c) => (
            <Card key={fqn(c)} className="p-5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-medium text-[var(--text)]">{fqn(c)}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    <Badge severity="info">{c.sensitive_type}</Badge>
                    <Badge severity="neutral">{c.classification}</Badge>
                  </div>
                </div>
                <StatusBadge severity={riskSeverity(c.privacy_risk_level)} label={c.privacy_risk_level} />
              </div>

              <dl className="mt-4 space-y-2 text-sm">
                <KV k="Confidence" v={`${c.confidence_score} (${c.confidence_band})`} />
                <div>
                  <dt className="text-xs text-[var(--text-muted)]">Masked evidence</dt>
                  <dd className="mt-0.5 font-mono text-xs text-[var(--text)]">{c.evidence_summary}</dd>
                </div>
                <KV k="Matched rules" v={c.matched_rule_ids.length ? c.matched_rule_ids.join(', ') : '—'} />
                <KV k="Recommended protection" v={c.recommended_action} />
              </dl>
            </Card>
          ))}
        </div>
      )}
    </>
  )
}

function KV({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex flex-col">
      <dt className="text-xs text-[var(--text-muted)]">{k}</dt>
      <dd className="text-[var(--text)]">{v}</dd>
    </div>
  )
}

function FindingsTab({ data }: { data: RunResults }) {
  if (data.findings.length === 0) {
    return <EmptyState title="No table-level findings" description="No quasi-identifier combinations were flagged for the profiled tables." />
  }
  return (
    <div className="space-y-3">
      {data.findings.map((f, i) => (
        <Card key={`${f.schema_name}.${f.table_name}-${i}`} className="p-5">
          <div className="flex items-start justify-between gap-2">
            <p className="font-medium text-[var(--text)]">{f.schema_name}.{f.table_name}</p>
            <StatusBadge severity={riskSeverity(f.combined_risk)} label={`Combined: ${f.combined_risk}`} />
          </div>
          <p className="mt-2 text-sm text-[var(--text)]">{f.narrative}</p>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <div>
              <p className="mb-1 text-xs text-[var(--text-muted)]">Contributing columns</p>
              <div className="flex flex-wrap gap-1.5">
                {f.contributing_columns.map((c) => <Badge key={c} severity="neutral">{c}</Badge>)}
              </div>
            </div>
            <div>
              <p className="mb-1 text-xs text-[var(--text-muted)]">Quasi-identifier groups</p>
              <div className="flex flex-wrap gap-1.5">
                {f.quasi_identifier_groups.length
                  ? f.quasi_identifier_groups.map((g) => <Badge key={g} severity="warn">{g}</Badge>)
                  : <span className="text-xs text-[var(--text-muted)]">—</span>}
              </div>
            </div>
          </div>
        </Card>
      ))}
    </div>
  )
}
