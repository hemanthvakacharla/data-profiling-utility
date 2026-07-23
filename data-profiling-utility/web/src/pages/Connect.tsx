import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { testConnection, ApiError } from '../lib/api'
import { useApp } from '../state/app'
import type { AuthMode, TestConnectionResult } from '../lib/types'
import {
  Button,
  Card,
  Field,
  Input,
  LinkButton,
  PageHeader,
  Select,
  Spinner,
  StatusBadge,
  Toggle,
} from '../components/ui'

const AUTH_OPTIONS: { value: AuthMode; label: string; disabled?: boolean }[] = [
  { value: 'entra_mfa', label: 'Microsoft Entra ID – MFA' },
  { value: 'entra_service_principal', label: 'Service Principal' },
  { value: 'managed_identity', label: 'Managed Identity' },
  { value: 'sql_login', label: 'SQL Login (unavailable)', disabled: true },
]

function ResultCard({ r }: { r: TestConnectionResult }) {
  if (r.status === 'succeeded') {
    return (
      <Card className="mt-5 border-[var(--ok)] p-5">
        <div className="flex items-center gap-2">
          <StatusBadge severity="ok" label="Connection succeeded" />
        </div>
        <dl className="mt-4 grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
          <Row k="Authenticated identity" v={r.authenticated_identity} />
          <Row k="Server" v={r.server} />
          <Row k="Latency" v={r.latency_ms != null ? `${r.latency_ms} ms` : null} />
          <Row k="Server version" v={r.server_version} />
          <Row k="Encryption" v={r.encryption} />
          <Row k="Correlation ID" v={r.correlation_id} mono />
        </dl>
      </Card>
    )
  }
  return (
    <Card className="mt-5 border-[var(--danger)] p-5">
      <div className="flex items-center gap-2">
        <StatusBadge severity="danger" label="Connection failed" />
      </div>
      <dl className="mt-4 grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        <Row k="Error category" v={r.error_category} />
        <Row k="Error code" v={r.error_code} />
        <Row k="Server" v={r.server} />
        <Row k="Correlation ID" v={r.correlation_id} mono />
      </dl>
      {r.guidance ? (
        <p className="mt-3 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-sm text-[var(--text)]">
          {r.guidance}
        </p>
      ) : null}
    </Card>
  )
}

function Row({ k, v, mono }: { k: string; v: string | null; mono?: boolean }) {
  if (!v) return null
  return (
    <div className="flex flex-col">
      <dt className="text-xs text-[var(--text-muted)]">{k}</dt>
      <dd className={`text-[var(--text)] ${mono ? 'font-mono text-xs' : ''}`}>{v}</dd>
    </div>
  )
}

export default function Connect() {
  const { setServer } = useApp()
  const nav = useNavigate()
  const [demoLoading, setDemoLoading] = useState(false)
  const [connectionName, setConnectionName] = useState('')
  const [server, setServerField] = useState('')
  const [authMode, setAuthMode] = useState<AuthMode>('entra_mfa')
  const [encrypt, setEncrypt] = useState(true)
  const [trustCert, setTrustCert] = useState(false)
  const [timeout, setTimeout] = useState(30)

  const [testing, setTesting] = useState(false)
  const [result, setResult] = useState<TestConnectionResult | null>(null)
  const [error, setError] = useState<{ message: string; correlationId: string } | null>(null)

  const succeeded = result?.status === 'succeeded'

  const onLoadDemo = async () => {
    setDemoLoading(true)
    setResult(null)
    setError(null)
    try {
      const r = await testConnection({
        server_type: 'database_engine',
        server: 'demo',
        auth_mode: 'entra_mfa',
        encrypt: true,
        trust_server_certificate: false,
        connection_timeout: 30,
      })
      if (r.status === 'succeeded') {
        setServer('demo')
        nav('/databases')
      } else {
        setResult(r)
      }
    } catch (e) {
      if (e instanceof ApiError) setError({ message: e.message, correlationId: e.correlationId })
      else setError({ message: e instanceof Error ? e.message : 'Demo load failed', correlationId: '' })
    } finally {
      setDemoLoading(false)
    }
  }

  const onTest = async () => {
    setTesting(true)
    setResult(null)
    setError(null)
    try {
      const r = await testConnection({
        connection_name: connectionName || undefined,
        server_type: 'database_engine',
        server: server.trim(),
        auth_mode: authMode,
        encrypt,
        trust_server_certificate: trustCert,
        connection_timeout: timeout,
      })
      setResult(r)
      if (r.status === 'succeeded') setServer(server.trim())
    } catch (e) {
      if (e instanceof ApiError) setError({ message: e.message, correlationId: e.correlationId })
      else setError({ message: e instanceof Error ? e.message : 'Test failed', correlationId: '' })
    } finally {
      setTesting(false)
    }
  }

  return (
    <>
      <PageHeader
        title="New Connection"
        description="Connect to an approved SQL Server Database Engine instance."
        breadcrumb={[{ label: 'Home', to: '/' }, { label: 'New Connection' }]}
      />

      <Card className="mb-5 max-w-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-[var(--text)]">Just exploring?</p>
            <p className="text-xs text-[var(--text-muted)]">
              Load a built-in demo environment to walk through profiling end-to-end.
            </p>
          </div>
          <Button variant="secondary" onClick={() => void onLoadDemo()} disabled={demoLoading}>
            {demoLoading ? <Spinner label="Loading demo" /> : 'Load demo environment (no SQL Server needed)'}
          </Button>
        </div>
      </Card>

      <Card className="max-w-2xl p-6">
        <form
          className="flex flex-col gap-5"
          onSubmit={(e) => {
            e.preventDefault()
            void onTest()
          }}
        >
          <Field label="Connection Name (optional)" htmlFor="cn">
            <Input id="cn" value={connectionName} onChange={(e) => setConnectionName(e.target.value)} placeholder="e.g. Finance Reporting" />
          </Field>

          <Field label="Server Type" htmlFor="st">
            <Select id="st" value="database_engine" disabled>
              <option value="database_engine">Database Engine</option>
              <option value="analysis_services" disabled>Analysis Services (coming soon)</option>
              <option value="integration_services" disabled>Integration Services (coming soon)</option>
              <option value="reporting_services" disabled>Reporting Services (coming soon)</option>
            </Select>
          </Field>

          <Field label="Server Name" htmlFor="sn">
            <Input id="sn" required value={server} onChange={(e) => setServerField(e.target.value)} placeholder="sqlserver.database.windows.net" />
          </Field>

          <Field
            label="Authentication"
            htmlFor="auth"
            help="Microsoft Entra ID with MFA is the approved sign-in method. Service Principal and Managed Identity use platform-managed credentials."
          >
            <Select id="auth" value={authMode} onChange={(e) => setAuthMode(e.target.value as AuthMode)}>
              {AUTH_OPTIONS.map((o) => (
                <option key={o.value} value={o.value} disabled={o.disabled}>
                  {o.label}
                </option>
              ))}
            </Select>
          </Field>

          <div className="flex items-center justify-between">
            <label htmlFor="enc" className="flex items-center text-sm font-medium text-[var(--text)]">
              Encrypt Connection
              <span className="ml-1 inline-flex h-4 w-4 cursor-help items-center justify-center rounded-full border border-[var(--border-strong)] text-[10px] text-[var(--text-muted)]" title="Encrypts data in transit between the client and SQL Server. Keep enabled.">?</span>
            </label>
            <Toggle id="enc" checked={encrypt} onChange={setEncrypt} label="Encrypt connection" />
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="tsc" className="flex items-center text-sm font-medium text-[var(--text)]">
                Trust Server Certificate
                <span className="ml-1 inline-flex h-4 w-4 cursor-help items-center justify-center rounded-full border border-[var(--border-strong)] text-[10px] text-[var(--text-muted)]" title="Skips validation of the server's TLS certificate. Only enable for trusted internal servers with self-signed certificates.">?</span>
              </label>
              <Toggle id="tsc" checked={trustCert} onChange={setTrustCert} label="Trust server certificate" />
            </div>
            {trustCert ? (
              <p className="mt-1.5 text-xs text-[var(--warn)]">
                Warning: the server's certificate will not be validated. Use only for trusted internal servers.
              </p>
            ) : null}
          </div>

          <Field label="Connection Timeout (seconds)" htmlFor="to">
            <Input
              id="to"
              type="number"
              min={1}
              max={300}
              value={timeout}
              onChange={(e) => setTimeout(Number(e.target.value) || 30)}
              className="max-w-[8rem]"
            />
          </Field>

          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={testing || !server.trim()}>
              {testing ? <Spinner label="Testing" /> : 'Test Connection'}
            </Button>
            {succeeded ? (
              <LinkButton to="/databases" variant="secondary">
                Continue to Databases →
              </LinkButton>
            ) : null}
          </div>
        </form>
      </Card>

      {error ? (
        <Card className="mt-5 max-w-2xl border-[var(--danger)] p-5">
          <StatusBadge severity="danger" label="Request failed" />
          <p className="mt-2 text-sm text-[var(--text)]">{error.message}</p>
          {error.correlationId ? (
            <p className="mt-1 font-mono text-xs text-[var(--text-muted)]">Correlation ID: {error.correlationId}</p>
          ) : null}
        </Card>
      ) : null}

      {result ? (
        <div className="max-w-2xl">
          <ResultCard r={result} />
        </div>
      ) : null}
    </>
  )
}
