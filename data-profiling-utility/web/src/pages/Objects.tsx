import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listObjects } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { useApp } from '../state/app'
import type { ObjectInfo } from '../lib/types'
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  LinkButton,
  PageHeader,
  SearchInput,
  Select,
  Skeleton,
  Badge,
} from '../components/ui'

const keyOf = (o: ObjectInfo) => `${o.schema_name}.${o.name}`
type TypeFilter = 'all' | 'TABLE' | 'VIEW'

export default function Objects() {
  const { server, database, selectedObjects, setSelectedObjects } = useApp()
  const nav = useNavigate()
  const [rawSearch, setRawSearch] = useState('')
  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState<TypeFilter>('all')

  // debounce search input (250ms)
  useEffect(() => {
    const t = window.setTimeout(() => setSearch(rawSearch), 250)
    return () => window.clearTimeout(t)
  }, [rawSearch])

  const { data, loading, error, reload } = useAsync(
    () =>
      server && database ? listObjects(server, database) : Promise.resolve({ schemas: [], objects: [] }),
    [server, database],
  )

  const selected = useMemo(() => new Set(selectedObjects), [selectedObjects])

  const grouped = useMemo(() => {
    const q = search.trim().toLowerCase()
    const objs = (data?.objects ?? []).filter((o) => {
      if (typeFilter !== 'all' && o.object_type.toUpperCase() !== typeFilter) return false
      if (q && !o.name.toLowerCase().includes(q) && !o.schema_name.toLowerCase().includes(q)) return false
      return true
    })
    const map = new Map<string, ObjectInfo[]>()
    for (const o of objs) {
      const arr = map.get(o.schema_name) ?? []
      arr.push(o)
      map.set(o.schema_name, arr)
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]))
  }, [data, search, typeFilter])

  const toggle = (k: string) => {
    const next = new Set(selected)
    if (next.has(k)) next.delete(k)
    else next.add(k)
    setSelectedObjects([...next])
  }

  const toggleSchema = (objs: ObjectInfo[]) => {
    const keys = objs.map(keyOf)
    const allSelected = keys.every((k) => selected.has(k))
    const next = new Set(selected)
    if (allSelected) keys.forEach((k) => next.delete(k))
    else keys.forEach((k) => next.add(k))
    setSelectedObjects([...next])
  }

  if (!server || !database) {
    return (
      <>
        <PageHeader title="Objects" breadcrumb={[{ label: 'Home', to: '/' }, { label: 'Objects' }]} />
        <EmptyState
          title={!server ? 'No server connected' : 'No database selected'}
          description="Select a server and database before exploring schema objects."
          action={<LinkButton to={!server ? '/connect' : '/databases'}>{!server ? 'Start New Connection' : 'Choose Database'}</LinkButton>}
        />
      </>
    )
  }

  return (
    <>
      <PageHeader
        title="Objects"
        description={`${server} · ${database}`}
        breadcrumb={[{ label: 'Home', to: '/' }, { label: 'Databases', to: '/databases' }, { label: 'Objects' }]}
        actions={<Button variant="secondary" onClick={reload}>Refresh</Button>}
      />

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="w-full max-w-sm">
          <SearchInput value={rawSearch} onChange={setRawSearch} ariaLabel="Search objects" placeholder="Search tables and views…" />
        </div>
        <div className="w-40">
          <Select aria-label="Object type filter" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value as TypeFilter)}>
            <option value="all">All types</option>
            <option value="TABLE">Tables</option>
            <option value="VIEW">Views</option>
          </Select>
        </div>
        <div className="ml-auto flex items-center gap-3">
          <span className="text-sm text-[var(--text-muted)]">{selected.size} selected</span>
          <Button variant="ghost" onClick={() => setSelectedObjects([])} disabled={selected.size === 0}>
            Clear selection
          </Button>
        </div>
      </div>

      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-12" />)}
        </div>
      ) : error ? (
        <ErrorState message={error.message} correlationId={error.correlationId} onRetry={reload} />
      ) : grouped.length === 0 ? (
        <EmptyState title="No objects found" description="No tables or views matched your search and filters." />
      ) : (
        <div className="space-y-4">
          {grouped.map(([schema, objs]) => {
            const keys = objs.map(keyOf)
            const allSelected = keys.every((k) => selected.has(k))
            return (
              <Card key={schema} className="overflow-hidden">
                <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--surface-2)] px-4 py-2.5">
                  <div className="flex items-center gap-2">
                    <label className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
                      <input
                        type="checkbox"
                        checked={allSelected}
                        onChange={() => toggleSchema(objs)}
                        aria-label={`Select all objects in schema ${schema}`}
                      />
                      {schema}
                    </label>
                    <span className="text-xs text-[var(--text-muted)]">({objs.length})</span>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-xs text-[var(--text-muted)]">
                        <th className="w-8 px-4 py-2"></th>
                        <th className="px-2 py-2 font-medium">Name</th>
                        <th className="px-2 py-2 font-medium">Type</th>
                        <th className="px-2 py-2 text-right font-medium">Columns</th>
                        <th className="px-4 py-2 text-right font-medium">Est. rows</th>
                      </tr>
                    </thead>
                    <tbody>
                      {objs.map((o) => {
                        const k = keyOf(o)
                        const isView = o.object_type.toUpperCase() === 'VIEW'
                        return (
                          <tr key={k} className="border-t border-[var(--border)] hover:bg-[var(--surface-2)]">
                            <td className="px-4 py-2">
                              <input
                                type="checkbox"
                                checked={selected.has(k)}
                                onChange={() => toggle(k)}
                                aria-label={`Select ${o.schema_name}.${o.name}`}
                              />
                            </td>
                            <td className="px-2 py-2 font-medium text-[var(--text)]">{o.name}</td>
                            <td className="px-2 py-2">
                              <Badge severity={isView ? 'info' : 'neutral'}>{isView ? 'View' : 'Table'}</Badge>
                            </td>
                            <td className="px-2 py-2 text-right text-[var(--text-muted)]">{o.column_count}</td>
                            <td className="px-4 py-2 text-right text-[var(--text-muted)]">
                              {o.estimated_rows != null ? o.estimated_rows.toLocaleString() : '—'}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </Card>
            )
          })}
        </div>
      )}

      <div className="mt-6 flex items-center gap-3 border-t border-[var(--border)] pt-4">
        <Button disabled={selected.size === 0} onClick={() => nav('/profile/configure')}>
          Configure Profiling →
        </Button>
        <span className="text-xs text-[var(--text-muted)]">
          {selected.size === 0
            ? 'Select at least one table or view to continue.'
            : `${selected.size} object${selected.size === 1 ? '' : 's'} selected.`}
        </span>
      </div>
    </>
  )
}
