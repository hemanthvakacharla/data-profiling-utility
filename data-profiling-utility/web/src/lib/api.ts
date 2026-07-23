import type {
  AuthStatus,
  AuthUser,
  ConnectionRequest,
  DatabasesResult,
  Envelope,
  Health,
  LamLogFilters,
  LamLogQueryResult,
  LamLogSummary,
  ObjectsResult,
  RunRequest,
  RunResults,
  RunStatus,
  RunsResult,
  SensitiveResult,
  TestConnectionResult,
} from './types'

export class ApiError extends Error {
  code: string
  correlationId: string
  constructor(code: string, message: string, correlationId: string) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.correlationId = correlationId
  }
}

export async function apiFetch<T>(path: string, opts: RequestInit = {}): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, {
      credentials: 'include',
      headers: {
        Accept: 'application/json',
        ...(opts.body ? { 'Content-Type': 'application/json' } : {}),
        ...(opts.headers ?? {}),
      },
      ...opts,
    })
  } catch {
    throw new ApiError(
      'NETWORK_ERROR',
      'Unable to reach the server. Check that the backend is running.',
      '',
    )
  }

  let env: Envelope<T>
  try {
    env = (await res.json()) as Envelope<T>
  } catch {
    throw new ApiError(
      'INVALID_RESPONSE',
      `Unexpected response from server (HTTP ${res.status}).`,
      res.headers.get('X-Correlation-ID') ?? '',
    )
  }

  const correlationId = env.correlationId ?? res.headers.get('X-Correlation-ID') ?? ''
  if (!env.success || env.error) {
    const e = env.error
    throw new ApiError(e?.code ?? 'INTERNAL_ERROR', e?.message ?? 'Request failed', correlationId)
  }
  return env.data as T
}

const qs = (params: Record<string, string | number | boolean | undefined>): string => {
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '' && v !== null) sp.set(k, String(v))
  }
  const s = sp.toString()
  return s ? `?${s}` : ''
}

// --- typed wrappers ---

export const health = () => apiFetch<Health>('/api/healthz')

export const getAuthStatus = () => apiFetch<AuthStatus>('/api/auth/status')

export const getMe = () => apiFetch<AuthUser>('/api/auth/me')

export const startLogin = () => apiFetch<{ authorizationUrl: string }>('/api/auth/login')

export const devLogin = () => apiFetch<AuthUser>('/api/auth/dev-login', { method: 'POST' })

export const logout = () =>
  apiFetch<{ signedOut: boolean }>('/api/auth/logout', { method: 'POST' })

export const testConnection = (req: ConnectionRequest) =>
  apiFetch<TestConnectionResult>('/api/connections/test', {
    method: 'POST',
    body: JSON.stringify(req),
  })

export const listDatabases = (server: string) =>
  apiFetch<DatabasesResult>(`/api/databases${qs({ server })}`)

export const listObjects = (server: string, database: string) =>
  apiFetch<ObjectsResult>(`/api/objects${qs({ server, database, include_views: true })}`)

export const createRun = (req: RunRequest) =>
  apiFetch<RunStatus>('/api/runs', { method: 'POST', body: JSON.stringify(req) })

export const listRuns = () => apiFetch<RunsResult>('/api/runs')

export const getRunStatus = (runId: string) =>
  apiFetch<RunStatus>(`/api/runs/${encodeURIComponent(runId)}/status`)

export const getRunResults = (runId: string) =>
  apiFetch<RunResults>(`/api/runs/${encodeURIComponent(runId)}/results`)

export const getSensitive = (runId: string) =>
  apiFetch<SensitiveResult>(`/api/runs/${encodeURIComponent(runId)}/sensitive`)

export const queryLamLog = (filters: LamLogFilters) =>
  apiFetch<LamLogQueryResult>(`/api/lamlog${qs({ ...filters })}`)

export const lamlogSummary = () => apiFetch<LamLogSummary>('/api/lamlog/summary')
