import {
  useId,
  useState,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
} from 'react'
import { Link } from 'react-router-dom'

type Variant = 'primary' | 'secondary' | 'danger' | 'ghost'

const btnBase =
  'inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-offset-2'

const btnVariants: Record<Variant, string> = {
  primary:
    'bg-[var(--primary)] text-[var(--primary-fg)] hover:bg-[var(--primary-hover)] border border-transparent',
  secondary:
    'bg-[var(--surface)] text-[var(--text)] border border-[var(--border-strong)] hover:bg-[var(--surface-2)]',
  danger: 'bg-[var(--danger)] text-white hover:opacity-90 border border-transparent',
  ghost: 'bg-transparent text-[var(--text)] hover:bg-[var(--surface-2)] border border-transparent',
}

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return <button className={`${btnBase} ${btnVariants[variant]} ${className}`} {...props} />
}

export function LinkButton({
  variant = 'primary',
  to,
  className = '',
  children,
}: {
  variant?: Variant
  to: string
  className?: string
  children: ReactNode
}) {
  return (
    <Link to={to} className={`${btnBase} ${btnVariants[variant]} ${className}`}>
      {children}
    </Link>
  )
}

export function Card({
  className = '',
  children,
}: {
  className?: string
  children: ReactNode
}) {
  return (
    <div
      className={`rounded-lg border border-[var(--border)] bg-[var(--surface)] ${className}`}
    >
      {children}
    </div>
  )
}

type Severity = 'neutral' | 'info' | 'ok' | 'warn' | 'danger'

const sevStyles: Record<Severity, string> = {
  neutral: 'bg-[var(--surface-2)] text-[var(--text-muted)] border-[var(--border-strong)]',
  info: 'bg-[var(--info-bg)] text-[var(--info)] border-[var(--info)]',
  ok: 'bg-[var(--ok-bg)] text-[var(--ok)] border-[var(--ok)]',
  warn: 'bg-[var(--warn-bg)] text-[var(--warn)] border-[var(--warn)]',
  danger: 'bg-[var(--danger-bg)] text-[var(--danger)] border-[var(--danger)]',
}

export function Badge({
  severity = 'neutral',
  children,
  className = '',
}: {
  severity?: Severity
  children: ReactNode
  className?: string
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs font-medium ${sevStyles[severity]} ${className}`}
    >
      {children}
    </span>
  )
}

// Non-color-safe status badge: always includes a text label + a shape dot.
export function StatusBadge({
  severity,
  label,
}: {
  severity: Severity
  label: string
}) {
  const dot: Record<Severity, string> = {
    neutral: '●',
    info: 'ℹ',
    ok: '✓',
    warn: '▲',
    danger: '✕',
  }
  return (
    <Badge severity={severity}>
      <span aria-hidden>{dot[severity]}</span>
      <span>{label}</span>
    </Badge>
  )
}

export function HelpTip({ text }: { text: string }) {
  return (
    <span
      tabIndex={0}
      role="note"
      aria-label={text}
      title={text}
      className="ml-1 inline-flex h-4 w-4 cursor-help items-center justify-center rounded-full border border-[var(--border-strong)] text-[10px] text-[var(--text-muted)]"
    >
      ?
    </span>
  )
}

export function Field({
  label,
  help,
  error,
  children,
  htmlFor,
}: {
  label: string
  help?: string
  error?: string
  children: ReactNode
  htmlFor?: string
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={htmlFor} className="flex items-center text-sm font-medium text-[var(--text)]">
        {label}
        {help ? <HelpTip text={help} /> : null}
      </label>
      {children}
      {error ? <p className="text-xs text-[var(--danger)]">{error}</p> : null}
    </div>
  )
}

const inputCls =
  'w-full rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-muted)] disabled:opacity-50'

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={`${inputCls} ${props.className ?? ''}`} {...props} />
}

export function Select({
  className = '',
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { children: ReactNode }) {
  return (
    <select className={`${inputCls} ${className}`} {...props}>
      {children}
    </select>
  )
}

export function SearchInput({
  value,
  onChange,
  placeholder = 'Search…',
  ariaLabel,
}: {
  value: string
  onChange: (v: string) => void
  placeholder?: string
  ariaLabel: string
}) {
  return (
    <div className="relative">
      <span aria-hidden className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)]">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="11" cy="11" r="7" />
          <path d="m21 21-4.3-4.3" />
        </svg>
      </span>
      <input
        type="search"
        aria-label={ariaLabel}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className={`${inputCls} pl-9`}
      />
    </div>
  )
}

export function Toggle({
  checked,
  onChange,
  label,
  id,
}: {
  checked: boolean
  onChange: (v: boolean) => void
  label: string
  id?: string
}) {
  const gid = useId()
  const btnId = id ?? gid
  return (
    <button
      type="button"
      id={btnId}
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-6 w-11 items-center rounded-full border transition-colors ${
        checked
          ? 'bg-[var(--primary)] border-[var(--primary)]'
          : 'bg-[var(--surface-2)] border-[var(--border-strong)]'
      }`}
    >
      <span
        className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
          checked ? 'translate-x-6' : 'translate-x-1'
        }`}
      />
    </button>
  )
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <span role="status" aria-live="polite" className="inline-flex items-center gap-2 text-[var(--text-muted)]">
      <svg className="animate-spin" width="18" height="18" viewBox="0 0 24 24" fill="none">
        <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" opacity="0.25" />
        <path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      </svg>
      <span className="text-sm">{label}…</span>
    </span>
  )
}

export function Skeleton({ className = '' }: { className?: string }) {
  return <div className={`animate-pulse rounded bg-[var(--surface-2)] ${className}`} />
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-[var(--border-strong)] px-6 py-12 text-center">
      <h3 className="text-base font-semibold text-[var(--text)]">{title}</h3>
      {description ? <p className="mt-1 max-w-md text-sm text-[var(--text-muted)]">{description}</p> : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  )
}

export function ErrorState({
  message,
  correlationId,
  onRetry,
}: {
  message: string
  correlationId?: string
  onRetry?: () => void
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-[var(--danger)] bg-[var(--danger-bg)] px-5 py-4"
    >
      <div className="flex items-start gap-3">
        <span aria-hidden className="mt-0.5 text-[var(--danger)]">✕</span>
        <div className="flex-1">
          <p className="text-sm font-semibold text-[var(--danger)]">Something went wrong</p>
          <p className="mt-1 text-sm text-[var(--text)]">{message}</p>
          {correlationId ? (
            <p className="mt-1 font-mono text-xs text-[var(--text-muted)]">
              Correlation ID: {correlationId}
            </p>
          ) : null}
          {onRetry ? (
            <div className="mt-3">
              <Button variant="secondary" onClick={onRetry}>
                Retry
              </Button>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  )
}

export interface Crumb {
  label: string
  to?: string
}

export function Breadcrumb({ items }: { items: Crumb[] }) {
  return (
    <nav aria-label="Breadcrumb">
      <ol className="flex flex-wrap items-center gap-1 text-xs text-[var(--text-muted)]">
        {items.map((c, i) => (
          <li key={i} className="flex items-center gap-1">
            {c.to && i < items.length - 1 ? (
              <Link to={c.to} className="hover:text-[var(--text)] hover:underline">
                {c.label}
              </Link>
            ) : (
              <span aria-current={i === items.length - 1 ? 'page' : undefined}>{c.label}</span>
            )}
            {i < items.length - 1 ? <span aria-hidden>/</span> : null}
          </li>
        ))}
      </ol>
    </nav>
  )
}

export function PageHeader({
  title,
  description,
  breadcrumb,
  actions,
}: {
  title: string
  description?: string
  breadcrumb?: Crumb[]
  actions?: ReactNode
}) {
  return (
    <div className="mb-6">
      {breadcrumb ? <Breadcrumb items={breadcrumb} /> : null}
      <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--text)]">{title}</h1>
          {description ? <p className="mt-1 text-sm text-[var(--text-muted)]">{description}</p> : null}
        </div>
        {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
      </div>
    </div>
  )
}

export function CopyButton({ value, label = 'Copy' }: { value: string; label?: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      aria-label={`Copy ${label}`}
      title={`Copy ${label}`}
      onClick={(e) => {
        e.stopPropagation()
        void navigator.clipboard?.writeText(value).then(() => {
          setCopied(true)
          setTimeout(() => setCopied(false), 1200)
        })
      }}
      className="inline-flex items-center rounded p-1 text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
    >
      {copied ? (
        <span className="text-xs text-[var(--ok)]">Copied</span>
      ) : (
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <rect x="9" y="9" width="13" height="13" rx="2" />
          <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
        </svg>
      )}
    </button>
  )
}
