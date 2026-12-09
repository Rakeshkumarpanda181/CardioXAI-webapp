import { useEffect, useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { BookOpen, ClipboardPlus, History, LayoutDashboard, LogOut, ShieldCheck } from 'lucide-react'
import { api } from '../api'
import { useAuth } from '../auth'

function Logo() {
  return (
    <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#0B5C8C" strokeWidth="2" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true">
      <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21.2l8.8-8.8a5.5 5.5 0 0 0 0-7.8z" />
      <path d="M3 12h4l2-3 3 6 2-3h7" />
    </svg>
  )
}

export default function Layout({ children }) {
  const { user, logout } = useAuth()
  const nav = useNavigate()
  const [health, setHealth] = useState(null)
  useEffect(() => {
    let alive = true
    const tick = () => api.health().then((h) => alive && setHealth(h)).catch(() => alive && setHealth(null))
    tick()
    const t = setInterval(tick, 30000)
    return () => { alive = false; clearInterval(t) }
  }, [])

  const links = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
    { to: '/assess', label: 'New assessment', icon: ClipboardPlus },
    { to: '/history', label: 'History', icon: History },
    { to: '/model', label: 'About the model', icon: BookOpen },
    ...(user?.role === 'admin' ? [{ to: '/admin', label: 'Admin', icon: ShieldCheck }] : []),
  ]
  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-5 py-3">
          <div className="flex items-center gap-2.5">
            <Logo />
            <div>
              <p className="text-lg font-bold leading-tight">CardioXAI</p>
              <p className="text-xs text-muted">Explainable early heart disease screening</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span className={`inline-flex items-center gap-1.5 text-xs font-medium ${health?.model_ready ? 'text-[#166534]' : 'text-mod'}`}>
              <span className={`size-2 rounded-full ${health?.model_ready ? 'bg-[#16a34a]' : 'bg-[#d97706]'}`} aria-hidden="true" />
              {health?.model_ready ? `Model ${health.model_version} ready` : health ? 'Model loading' : 'Server unreachable'}
            </span>
            <span className="text-muted">{user?.name}</span>
            <button className="btn-secondary" onClick={() => { logout(); nav('/login') }}>
              <LogOut className="size-4" aria-hidden="true" /> Sign out
            </button>
          </div>
        </div>
        <nav aria-label="Main" className="mx-auto flex max-w-7xl flex-wrap gap-1 px-5 pb-2">
          {links.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}
              className={({ isActive }) => `inline-flex min-h-11 items-center gap-2 rounded-lg px-3 text-sm font-medium ${isActive ? 'bg-brand-50 text-brand-700' : 'text-muted hover:bg-ground hover:text-ink'}`}>
              <Icon className="size-4" aria-hidden="true" /> {label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-8">{children}</main>
      <footer className="mx-auto max-w-7xl px-5 pb-8 text-xs text-muted">
        Decision support, not diagnosis. The treating clinician makes the final decision. No patient name, phone or ID is stored.
      </footer>
    </div>
  )
}
