import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

type Theme = 'light' | 'dark'

interface AppState {
  theme: Theme
  toggleTheme: () => void

  sidebarCollapsed: boolean
  toggleSidebar: () => void

  server: string | null
  database: string | null
  selectedObjects: string[] // "schema.name" keys
  runId: string | null
  setServer: (s: string | null) => void
  setDatabase: (d: string | null) => void
  setSelectedObjects: (keys: string[]) => void
  setRunId: (id: string | null) => void
  reset: () => void
}

const KEY = 'dpu.state.v1'

// Only non-sensitive UI/context state is persisted. No tokens/passwords exist client-side.
interface Persisted {
  theme?: Theme
  sidebarCollapsed?: boolean
  server?: string | null
  database?: string | null
  selectedObjects?: string[]
  runId?: string | null
}

function load(): Persisted {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '{}') as Persisted
  } catch {
    return {}
  }
}

const AppContext = createContext<AppState | null>(null)

export function AppProvider({ children }: { children: ReactNode }) {
  const initial = load()
  const prefersDark =
    typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches
  const [theme, setTheme] = useState<Theme>(initial.theme ?? (prefersDark ? 'dark' : 'light'))
  const [sidebarCollapsed, setSidebarCollapsed] = useState(initial.sidebarCollapsed ?? false)
  const [server, setServer] = useState<string | null>(initial.server ?? null)
  const [database, setDatabase] = useState<string | null>(initial.database ?? null)
  const [selectedObjects, setSelectedObjects] = useState<string[]>(initial.selectedObjects ?? [])
  const [runId, setRunId] = useState<string | null>(initial.runId ?? null)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    document.documentElement.setAttribute('data-theme', theme)
  }, [theme])

  useEffect(() => {
    const data: Persisted = { theme, sidebarCollapsed, server, database, selectedObjects, runId }
    localStorage.setItem(KEY, JSON.stringify(data))
  }, [theme, sidebarCollapsed, server, database, selectedObjects, runId])

  const toggleTheme = useCallback(() => setTheme((t) => (t === 'dark' ? 'light' : 'dark')), [])
  const toggleSidebar = useCallback(() => setSidebarCollapsed((c) => !c), [])

  // Changing the server invalidates the downstream selections.
  const setServerAndReset = useCallback((s: string | null) => {
    setServer(s)
    setDatabase(null)
    setSelectedObjects([])
  }, [])

  const setDatabaseAndReset = useCallback((d: string | null) => {
    setDatabase(d)
    setSelectedObjects([])
  }, [])

  const reset = useCallback(() => {
    setServer(null)
    setDatabase(null)
    setSelectedObjects([])
    setRunId(null)
  }, [])

  const value = useMemo<AppState>(
    () => ({
      theme,
      toggleTheme,
      sidebarCollapsed,
      toggleSidebar,
      server,
      database,
      selectedObjects,
      runId,
      setServer: setServerAndReset,
      setDatabase: setDatabaseAndReset,
      setSelectedObjects,
      setRunId,
      reset,
    }),
    [
      theme,
      toggleTheme,
      sidebarCollapsed,
      toggleSidebar,
      server,
      database,
      selectedObjects,
      runId,
      setServerAndReset,
      setDatabaseAndReset,
      reset,
    ],
  )

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useApp(): AppState {
  const ctx = useContext(AppContext)
  if (!ctx) throw new Error('useApp must be used within AppProvider')
  return ctx
}
