import { AlertTriangle, Loader2 } from 'lucide-react'

export const BAND = {
  low: { text: 'text-low', bg: 'bg-low-bg', label: 'Low' },
  moderate: { text: 'text-mod', bg: 'bg-mod-bg', label: 'Moderate' },
  high: { text: 'text-high', bg: 'bg-high-bg', label: 'High' },
}

export function Spinner({ label = 'Loading', className = '' }) {
  return (
    <span className={`inline-flex items-center gap-2 text-sm text-muted ${className}`} role="status">
      <Loader2 className="size-4 animate-spin" aria-hidden="true" /> {label}
    </span>
  )
}

export function ErrorNote({ children }) {
  if (!children) return null
  return (
    <p role="alert" className="flex items-start gap-2 rounded-lg bg-high-bg px-3 py-2 text-sm text-high">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" /> <span>{children}</span>
    </p>
  )
}

export function BandBadge({ band }) {
  const b = BAND[band] || BAND.low
  return <span className={`rounded-full px-3 py-1 text-xs font-bold ${b.bg} ${b.text}`}>{b.label} risk</span>
}

export function Stat({ label, value, hint }) {
  return (
    <div className="card">
      <p className="label">{label}</p>
      <p className="mt-1 text-2xl font-bold">{value ?? '—'}</p>
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </div>
  )
}

export function Bar({ value, max = 1, color = 'bg-brand-600' }) {
  const w = Math.max(0, Math.min(100, (Math.abs(value) / (max || 1)) * 100))
  return <div className="bar-track"><div className={`h-full rounded-full ${color}`} style={{ width: `${w}%` }} /></div>
}

export function PageHeader({ title, children, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-bold">{title}</h1>
        {children && <p className="mt-1 max-w-3xl text-sm text-muted">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
