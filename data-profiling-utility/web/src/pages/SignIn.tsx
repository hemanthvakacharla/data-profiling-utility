import { useEffect, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { devLogin, health, startLogin } from '../lib/api'
import { useAuth } from '../state/auth'
import { Button, Spinner } from '../components/ui'

export default function SignIn() {
  const { status, loading, refresh } = useAuth()
  const nav = useNavigate()
  const [version, setVersion] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    health().then((h) => setVersion(h.version)).catch(() => setVersion(null))
  }, [])

  useEffect(() => {
    if (!loading && status?.authenticated) nav('/', { replace: true })
  }, [loading, status, nav])

  const onMicrosoft = async () => {
    setBusy(true)
    setError(null)
    try {
      const { authorizationUrl } = await startLogin()
      window.location.href = authorizationUrl
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Sign-in is unavailable right now.')
      setBusy(false)
    }
  }

  const onDev = async () => {
    setBusy(true)
    setError(null)
    try {
      await devLogin()
      await refresh()
      nav('/', { replace: true })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Developer sign-in failed.')
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg)] px-4">
      <div className="w-full max-w-md">
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-8 shadow-sm">
          <div className="flex flex-col items-center text-center">
            <img src="/lam_logo.png" alt="Lam Research" className="h-9 w-auto" />
            <h1 className="mt-5 text-xl font-semibold tracking-tight text-[var(--text)]">
              Data Profiling Utility
            </h1>
            <p className="mt-2 text-sm text-[var(--text-muted)]">
              Securely connect to approved data sources and run enterprise data profiling operations.
            </p>
          </div>

          <div className="mt-7 flex flex-col gap-3">
            <Button onClick={onMicrosoft} disabled={busy} className="w-full">
              {busy ? <Spinner label="Redirecting" /> : 'Sign in with Microsoft'}
            </Button>
            {status?.devAuthEnabled ? (
              <Button variant="secondary" onClick={onDev} disabled={busy} className="w-full">
                Developer sign-in
              </Button>
            ) : null}
          </div>

          {error ? (
            <p role="alert" className="mt-4 rounded-md border border-[var(--danger)] bg-[var(--danger-bg)] px-3 py-2 text-sm text-[var(--danger)]">
              {error}
            </p>
          ) : null}

          <p className="mt-6 text-xs leading-relaxed text-[var(--text-muted)]">
            Access requires multi-factor authentication. Your session is protected and no
            credentials are stored in your browser. Activity is recorded for security and audit.
          </p>
        </div>

        <div className="mt-4 flex items-center justify-between px-1 text-xs text-[var(--text-muted)]">
          <span>{version ? `Version ${version}` : ' '}</span>
          <Link to="/help" className="hover:text-[var(--text)] hover:underline">
            Help
          </Link>
        </div>
      </div>
    </div>
  )
}
