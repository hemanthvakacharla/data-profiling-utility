import { useMemo, useState } from 'react'
import { PageHeader, SearchInput } from '../components/ui'

interface Topic {
  id: string
  title: string
  body: string[]
}

const TOPICS: Topic[] = [
  {
    id: 'getting-started',
    title: 'Getting Started',
    body: [
      'The Data Profiling Utility lets approved users connect to enterprise SQL Server data sources and inspect their schema objects in preparation for data profiling.',
      'A typical session flows from Home to New Connection, then to Databases, and finally to Objects. Your connection context (server and database) is remembered as you move between pages.',
    ],
  },
  {
    id: 'signing-in',
    title: 'Signing In with MFA',
    body: [
      'Sign in using your organizational Microsoft account. Selecting "Sign in with Microsoft" redirects you to Microsoft Entra ID, where you complete multi-factor authentication (MFA).',
      'After authenticating you are returned to the application with an active session. No passwords or tokens are stored in your browser. If your session expires you will be asked to sign in again.',
    ],
  },
  {
    id: 'connecting',
    title: 'Connecting to SQL Server',
    body: [
      'On the New Connection page, enter the server name and choose an authentication method. Microsoft Entra ID with MFA is the default and recommended option.',
      'Keep "Encrypt Connection" enabled so data is protected in transit. Only enable "Trust Server Certificate" for trusted internal servers with self-signed certificates. Use "Test Connection" to verify connectivity before continuing.',
    ],
  },
  {
    id: 'selecting-database',
    title: 'Selecting a Database',
    body: [
      'After a successful connection test, open the Databases page to see the databases available on that server. Databases you cannot access are shown greyed out, and read-only databases are labelled.',
      'Select a database to set it as your working context. You can then continue to the Objects explorer to browse its tables and views.',
    ],
  },
  {
    id: 'lamlog',
    title: 'LamLog and Troubleshooting',
    body: [
      'LamLog is the structured operational log for the utility. Every significant operation — sign-in, connection tests, discovery — is recorded as an event with a correlation ID.',
      'When something fails, note the correlation ID shown in the error and search for it in the LamLog viewer to see the full context. If LamLog reports that it is currently unavailable, event history cannot be retrieved until the service recovers.',
    ],
  },
  {
    id: 'security',
    title: 'Security and Privacy',
    body: [
      'Access is limited to authenticated users and enforced with multi-factor authentication. Connections are encrypted by default and credentials are never stored client-side.',
      'The utility records operational metadata for security and audit purposes. Sensitive values such as passwords, tokens, and raw data samples are deliberately excluded from logs.',
    ],
  },
]

export default function Help() {
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(TOPICS[0].id)

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return TOPICS
    return TOPICS.filter(
      (t) => t.title.toLowerCase().includes(q) || t.body.some((p) => p.toLowerCase().includes(q)),
    )
  }, [query])

  const current = TOPICS.find((t) => t.id === active) ?? TOPICS[0]

  return (
    <>
      <PageHeader
        title="Help Center"
        description="Guidance for connecting to data sources and running the Data Profiling Utility."
        breadcrumb={[{ label: 'Home', to: '/' }, { label: 'Help' }]}
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[16rem_1fr]">
        <aside>
          <div className="mb-3">
            <SearchInput value={query} onChange={setQuery} ariaLabel="Search help topics" placeholder="Search topics…" />
          </div>
          <nav aria-label="Help topics" className="flex flex-col gap-1">
            {filtered.map((t) => (
              <button
                key={t.id}
                onClick={() => setActive(t.id)}
                className={`rounded-md px-3 py-2 text-left text-sm ${
                  t.id === active
                    ? 'bg-[var(--surface-2)] font-medium text-[var(--text)]'
                    : 'text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]'
                }`}
              >
                {t.title}
              </button>
            ))}
            {filtered.length === 0 ? (
              <p className="px-3 py-2 text-sm text-[var(--text-muted)]">No topics matched.</p>
            ) : null}
          </nav>
        </aside>

        <article className="max-w-2xl">
          <h2 className="text-lg font-semibold text-[var(--text)]">{current.title}</h2>
          <div className="mt-3 space-y-3">
            {current.body.map((p, i) => (
              <p key={i} className="text-sm leading-relaxed text-[var(--text)]">{p}</p>
            ))}
          </div>
        </article>
      </div>
    </>
  )
}
