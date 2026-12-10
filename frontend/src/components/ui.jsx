import { useEffect, useRef } from 'react'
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
  return <span className={`inline-block whitespace-nowrap rounded-full px-3 py-1 text-xs font-bold ${b.bg} ${b.text}`}>{b.label} risk</span>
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
    <div className="mb-5 flex flex-col gap-4 sm:mb-6 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-xl font-bold tracking-tight sm:text-2xl">{title}</h1>
        {children && <p className="mt-1 max-w-3xl text-sm text-muted">{children}</p>}
      </div>
      {actions && <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap [&>*:only-child]:col-span-2">{actions}</div>}
    </div>
  )
}

export function Logo({ size = 28, light = false }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={light ? '#FFFFFF' : '#0B5C8C'} strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21.2l8.8-8.8a5.5 5.5 0 0 0 0-7.8z" />
      <path d="M3 12h4l2-3 3 6 2-3h7" />
    </svg>
  )
}

const DT = new Intl.DateTimeFormat('en-IN', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
const D = new Intl.DateTimeFormat('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })
export const fmtDateTime = (v) => (v ? DT.format(new Date(v)) : '—')
export const fmtDate = (v) => (v ? D.format(new Date(v)) : '—')


// Accessible confirmation dialog (used for permanent deletes).
export function ConfirmDialog({ open, title, children, confirmLabel = 'Delete', busy = false, onConfirm, onCancel }) {
  const ref = useRef(null)
  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) d.showModal()
    if (!open && d.open) d.close()
  }, [open])
  return (
    <dialog ref={ref} onCancel={(e) => { e.preventDefault(); if (!busy) onCancel() }}
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl border border-line bg-white p-0 text-ink shadow-xl backdrop:bg-[#0b1b2b]/50"
      aria-labelledby="confirm-title">
      <div className="space-y-3 p-5 sm:p-6">
        <h2 id="confirm-title" className="text-lg font-bold">{title}</h2>
        <div className="text-sm text-muted">{children}</div>
        <div className="grid grid-cols-2 gap-2 pt-2 sm:flex sm:justify-end">
          <button type="button" className="btn-secondary" onClick={onCancel} disabled={busy}>Cancel</button>
          <button type="button" onClick={onConfirm} disabled={busy}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-high px-4 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60">
            {busy ? 'Deleting…' : confirmLabel}
          </button>
        </div>
      </div>
    </dialog>
  )
}
