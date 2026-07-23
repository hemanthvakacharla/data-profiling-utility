import { useEffect, useRef, useState, type ReactNode } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { useApp } from '../state/app'
import { useAuth } from '../state/auth'
import { health, logout } from '../lib/api'
import type { Health } from '../lib/types'
import { Badge } from './ui'

const LOGO = '/lam_logo.png'

type IconName = 'home' | 'plug' | 'db' | 'objects' | 'runs' | 'log' | 'help'

function Icon({ name }: { name: IconName }) {
  const common = { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const }
  switch (name) {
    case 'home':
      return <svg {...common}><path d="M3 10.5 12 3l9 7.5" /><path d="M5 9v11h14V9" /></svg>
    case 'plug':
      return <svg {...common}><path d="M9 2v6M15 2v6" /><path d="M6 8h12v3a6 6 0 0 1-12 0Z" /><path d="M12 17v5" /></svg>
    case 'db':
      return <svg {...common}><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5" /><path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6" /></svg>
    case 'objects':
      return <svg {...common}><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></svg>
    case 'runs':
      return <svg {...common}><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>
    case 'log':
      return <svg {...common}><path d="M4 4h16v16H4z" /><path d="M8 8h8M8 12h8M8 16h5" /></svg>
    case 'help':
      return <svg {...common}><circle cx="12" cy="12" r="9" /><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.8.4-1 .9-1 1.7" /><path d="M12 17h.01" /></svg>
  }
}

const NAV: { to: string; label: string; icon: IconName; end?: boolean }[] = [
  { to: '/', label: 'Home', icon: 'home', end: true },
  { to: '/connect', label: 'New Connection', icon: 'plug' },
  { to: '/databases', label: 'Databases', icon: 'db' },
  { to: '/objects', label: 'Objects', icon: 'objects' },
  { to: '/runs', label: 'Runs', icon: 'runs' },
  { to: '/lamlog', label: 'LamLog', icon: 'log' },
  { to: '/help', label: 'Help', icon: 'help' },
]

function ThemeToggle() {
  const { theme, toggleTheme } = useApp()
  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
      title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
      className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-[var(--border-strong)] text-[var(--text)] hover:bg-[var(--surface-2)]"
    >
      {theme === 'dark' ? (
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>
      ) : (
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" /></svg>
      )}
    </button>
  )
}

function EnvBadge({ env }: { env?: string }) {
  if (!env) return null
  const e = env.toUpperCase()
  const sev = e === 'PROD' ? 'danger' : e === 'QA' ? 'warn' : 'info'
  return <Badge severity={sev}>{e}</Badge>
}

function UserMenu() {
  const { status } = useAuth()
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const user = status?.user

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const signOut = async () => {
    try {
      await logout()
    } catch {
      /* ignore — clear client state regardless */
    }
    nav('/signin')
  }

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        className="inline-flex items-center gap-2 rounded-md border border-[var(--border-strong)] px-3 py-1.5 text-sm text-[var(--text)] hover:bg-[var(--surface-2)]"
      >
        <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-[var(--primary)] text-xs font-semibold text-[var(--primary-fg)]">
          {(user?.display_name ?? '?').slice(0, 1).toUpperCase()}
        </span>
        <span className="hidden max-w-[12rem] truncate sm:inline">{user?.display_name ?? 'Account'}</span>
      </button>
      {open ? (
        <div
          role="menu"
          className="absolute right-0 z-20 mt-1 w-56 rounded-md border border-[var(--border)] bg-[var(--surface)] p-1 shadow-lg"
        >
          <div className="px-3 py-2">
            <p className="truncate text-sm font-medium text-[var(--text)]">{user?.display_name}</p>
            {user?.email ? <p className="truncate text-xs text-[var(--text-muted)]">{user.email}</p> : null}
          </div>
          <div className="my-1 border-t border-[var(--border)]" />
          <button
            role="menuitem"
            onClick={signOut}
            className="w-full rounded px-3 py-2 text-left text-sm text-[var(--text)] hover:bg-[var(--surface-2)]"
          >
            Sign out
          </button>
        </div>
      ) : null}
    </div>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
  const { sidebarCollapsed, toggleSidebar, server, database } = useApp()
  const [hz, setHz] = useState<Health | null>(null)

  useEffect(() => {
    health().then(setHz).catch(() => setHz(null))
  }, [])

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-[var(--border)] bg-[var(--surface)] px-4">
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="inline-flex h-9 w-9 items-center justify-center rounded-md text-[var(--text)] hover:bg-[var(--surface-2)]"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><path d="M3 6h18M3 12h18M3 18h18" /></svg>
        </button>
        <div className="flex items-center gap-2">
          <img src={LOGO} alt="Lam Research" className="h-6 w-auto" />
          <span className="text-sm font-semibold text-[var(--text)]">Data Profiling Utility</span>
        </div>
        <EnvBadge env={hz?.environment} />
        {server ? (
          <span className="hidden truncate text-xs text-[var(--text-muted)] md:inline">
            Server: {server}
            {database ? ` | Database: ${database}` : ''}
          </span>
        ) : null}
        <div className="ml-auto flex items-center gap-2">
          <NavLink
            to="/help"
            className="hidden rounded-md px-3 py-1.5 text-sm text-[var(--text)] hover:bg-[var(--surface-2)] sm:inline-flex"
          >
            Help
          </NavLink>
          <ThemeToggle />
          <UserMenu />
        </div>
      </header>

      <div className="flex flex-1">
        <aside
          className={`sticky top-14 h-[calc(100vh-3.5rem)] shrink-0 border-r border-[var(--border)] bg-[var(--surface)] p-2 transition-[width] ${
            sidebarCollapsed ? 'w-16' : 'w-60'
          }`}
        >
          {sidebarCollapsed ? (
            <div className="mb-2 flex justify-center py-2">
              <img src={LOGO} alt="Lam Research" className="h-6 w-auto" />
            </div>
          ) : null}
          <nav className="flex flex-col gap-1">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                title={sidebarCollapsed ? item.label : undefined}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-md px-3 py-2 text-sm ${
                    sidebarCollapsed ? 'justify-center' : ''
                  } ${
                    isActive
                      ? 'bg-[var(--surface-2)] font-medium text-[var(--text)]'
                      : 'text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]'
                  }`
                }
              >
                <Icon name={item.icon} />
                {!sidebarCollapsed ? <span>{item.label}</span> : null}
              </NavLink>
            ))}
          </nav>
        </aside>

        <main className="min-w-0 flex-1 px-4 py-6 sm:px-8">
          <div className="mx-auto max-w-6xl">{children}</div>
        </main>
      </div>
    </div>
  )
}
