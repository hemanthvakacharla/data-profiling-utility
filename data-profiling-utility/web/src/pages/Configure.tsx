import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { createRun, ApiError } from '../lib/api'
import { useApp } from '../state/app'
import type { RunObjectRef } from '../lib/types'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  LinkButton,
  PageHeader,
  Spinner,
} from '../components/ui'

// selectedObjects keys are "schema.name"; split on the first dot.
const toRef = (key: string): RunObjectRef => {
  const i = key.indexOf('.')
  return i < 0
    ? { schema_name: '', table: key }
    : { schema_name: key.slice(0, i), table: key.slice(i + 1) }
}

export default function Configure() {
  const { server, database, selectedObjects, setRunId } = useApp()
  const nav = useNavigate()
  const [sampleRows, setSampleRows] = useState(200)
  const [threshold, setThreshold] = useState(50)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<{ message: string; correlationId: string } | null>(null)

  if (!server || !database || selectedObjects.length === 0) {
    return (
      <>
        <PageHeader
          title="Configure Profiling"
          breadcrumb={[{ label: 'Home', to: '/' }, { label: 'Objects', to: '/objects' }, { label: 'Configure' }]}
        />
        <EmptyState
          title="Nothing to configure yet"
          description="Select a server, database, and at least one object before configuring a profiling run."
          action={<LinkButton to={!server ? '/connect' : !database ? '/databases' : '/objects'}>Choose objects</LinkButton>}
        />
      </>
    )
  }

  const objects = selectedObjects.map(toRef)

  const onRun = async () => {
    setSubmitting(true)
    setError(null)
    try {
      const run = await createRun({
        server,
        database,
        objects,
        options: { sample_rows: sampleRows, confidence_threshold: threshold },
      })
      setRunId(run.run_id)
      nav(`/profile/run/${run.run_id}`)
    } catch (e) {
      if (e instanceof ApiError) setError({ message: e.message, correlationId: e.correlationId })
      else setError({ message: e instanceof Error ? e.message : 'Failed to start run', correlationId: '' })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
      <PageHeader
        title="Configure Profiling"
        description={`${server} · ${database}`}
        breadcrumb={[{ label: 'Home', to: '/' }, { label: 'Objects', to: '/objects' }, { label: 'Configure' }]}
      />

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <Card className="p-5">
            <h2 className="mb-3 text-sm font-semibold text-[var(--text)]">Selected objects ({objects.length})</h2>
            <div className="flex flex-wrap gap-2">
              {objects.map((o) => (
                <Badge key={`${o.schema_name}.${o.table}`} severity="neutral">
                  {o.schema_name ? `${o.schema_name}.` : ''}
                  {o.table}
                </Badge>
              ))}
            </div>
          </Card>

          <Card className="p-5">
            <h2 className="mb-4 text-sm font-semibold text-[var(--text)]">Options</h2>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field
                label="Sample rows"
                htmlFor="sr"
                help="Number of rows sampled per object for detection. Higher values improve accuracy but take longer. 1–5000."
              >
                <Input
                  id="sr"
                  type="number"
                  min={1}
                  max={5000}
                  value={sampleRows}
                  onChange={(e) => setSampleRows(Math.min(5000, Math.max(1, Number(e.target.value) || 1)))}
                />
              </Field>
              <Field
                label="Confidence threshold"
                htmlFor="ct"
                help="Minimum confidence score (0–100) for a column to be treated as a confirmed detection."
              >
                <Input
                  id="ct"
                  type="number"
                  min={0}
                  max={100}
                  value={threshold}
                  onChange={(e) => setThreshold(Math.min(100, Math.max(0, Number(e.target.value) || 0)))}
                />
              </Field>
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <Card className="p-5">
            <h2 className="mb-3 text-sm font-semibold text-[var(--text)]">Review</h2>
            <dl className="space-y-2 text-sm">
              <Row k="Server" v={server} />
              <Row k="Database" v={database} />
              <Row k="Objects" v={String(objects.length)} />
              <Row k="Sample rows" v={String(sampleRows)} />
              <Row k="Confidence threshold" v={String(threshold)} />
            </dl>
            <div className="mt-5">
              <Button onClick={() => void onRun()} disabled={submitting} className="w-full">
                {submitting ? <Spinner label="Starting run" /> : 'Run Profiling'}
              </Button>
            </div>
          </Card>

          {error ? (
            <Card className="border-[var(--danger)] p-4">
              <p className="text-sm font-semibold text-[var(--danger)]">Could not start run</p>
              <p className="mt-1 text-sm text-[var(--text)]">{error.message}</p>
              {error.correlationId ? (
                <p className="mt-1 font-mono text-xs text-[var(--text-muted)]">Correlation ID: {error.correlationId}</p>
              ) : null}
            </Card>
          ) : null}
        </div>
      </div>
    </>
  )
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <dt className="text-[var(--text-muted)]">{k}</dt>
      <dd className="truncate font-medium text-[var(--text)]" title={v}>{v}</dd>
    </div>
  )
}
