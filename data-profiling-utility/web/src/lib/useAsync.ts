import { useCallback, useEffect, useState } from 'react'
import { ApiError } from './api'

export interface AsyncState<T> {
  data: T | null
  loading: boolean
  error: { message: string; code: string; correlationId: string } | null
  reload: () => void
}

// Runs `fn` on mount and whenever `deps` change. Returns data/loading/error + reload.
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]): AsyncState<T> {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<AsyncState<T>['error']>(null)
  const [nonce, setNonce] = useState(0)

  const reload = useCallback(() => setNonce((n) => n + 1), [])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    fn()
      .then((d) => {
        if (!cancelled) setData(d)
      })
      .catch((e: unknown) => {
        if (cancelled) return
        if (e instanceof ApiError) {
          setError({ message: e.message, code: e.code, correlationId: e.correlationId })
        } else {
          setError({ message: e instanceof Error ? e.message : 'Unknown error', code: 'UNKNOWN', correlationId: '' })
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce])

  return { data, loading, error, reload }
}
