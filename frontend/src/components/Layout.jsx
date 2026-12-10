import { useEffect, useRef, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { BookOpen, ClipboardPlus, History, KeyRound, LayoutDashboard, LogOut, ShieldCheck } from 'lucide-react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Logo } from './ui'

function useHealth() {
  const [health, setHealth] = useState(null)
  useEffect(() => {
    let alive = true
    const tick = () => api.health().then((h) => alive && setHealth(h)).catch(() => alive && setHealth(false))
    tick()
    const t = setInterval(tick, 30000)
    return () => { alive = false; clearInterval(t) }
  }, [])
  return health
}

function ModelStatus({ health, compact = false }) {
  const ready = health && health.model_ready
  const text = ready ? `Model ${health.model_version} ready` : health === false ? 'Server unreachable' : 'Model loading…'
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-medium ${ready ? 'text-[#166534]' : 'text-mod'}`}
      title={text} role="status">
      <span className={`size-2 shrink-0 rounded-full ${ready ? 'bg-[#16a34a]' : 'animate-pulse bg-[#d97706]'}`} aria-hidden="true" />
      <span className={compact ? 'sr-only' : ''}>{text}</span>
    </span>
  )
}

const initials = (name = '') => name.split(/[\s.]+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('')

export default function Layout({ children }) {
  const { user, logout } = useAuth()
  const nav = useNavigate()
  const loc = useLocation()
  const health = useHealth()
  const [menu, setMenu] = useState(false)
  const menuRef = useRef(null)

  useEffect(() => { setMenu(false); window.scrollTo(0, 0) }, [loc.pathname])
  useEffect(() => {
    if (!menu) return
    const close = (e) => { if (menuRef.current && !menuRef.current.contains(e.target)) setMenu(false) }
    const esc = (e) => e.key === 'Escape' && setMenu(false)
    document.addEventListener('pointerdown', close)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('pointerdown', close); document.removeEventListener('keydown', esc) }
  }, [menu])

  const signOut = () => { logout(); nav('/login') }
  const links = [
    { to: '/', label: 'Dashboard', short: 'Home', icon: LayoutDashboard, end: true },
    { to: '/assess', label: 'New assessment', short: 'Assess', icon: ClipboardPlus },
    { to: '/history', label: 'History', short: 'History', icon: History },
    { to: '/model', label: 'About the model', short: 'Model', icon: BookOpen },
    ...(user?.role === 'admin' ? [{ to: '/admin', label: 'Admin', short: 'Admin', icon: ShieldCheck }] : []),
  ]

  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-white focus:px-3 focus:py-2">Skip to content</a>

      {/* Laptop / desktop: sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-line bg-white lg:flex">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <Logo size={30} />
          <div>
            <p className="text-lg font-bold leading-tight">CardioXAI</p>
            <p className="text-xs text-muted">Heart disease screening</p>
          </div>
        </div>
        <nav aria-label="Main" className="flex-1 space-y-1 px-3">
          {links.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}
              className={({ isActive }) => `flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm font-medium transition-colors ${isActive ? 'bg-brand-50 text-brand-700' : 'text-muted hover:bg-ground hover:text-ink'}`}>
              <Icon className="size-[18px]" aria-hidden="true" /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="space-y-3 border-t border-line p-4">
          <ModelStatus health={health} />
          <div className="flex items-center gap-3">
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-600 text-xs font-bold text-white" aria-hidden="true">{initials(user?.name)}</span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold">{user?.name}</p>
              <p className="truncate text-xs capitalize text-muted">{user?.role}{user?.hospital ? ` · ${user.hospital}` : ''}</p>
            </div>
            <NavLink to="/account" className="grid size-10 place-items-center rounded-lg text-muted hover:bg-ground hover:text-ink" aria-label="Change password" title="Change password">
              <KeyRound className="size-[18px]" aria-hidden="true" />
            </NavLink>
            <button onClick={signOut} className="grid size-10 place-items-center rounded-lg text-muted hover:bg-ground hover:text-ink" aria-label="Sign out" title="Sign out">
              <LogOut className="size-[18px]" aria-hidden="true" />
            </button>
          </div>
        </div>
      </aside>

      {/* Phone / tablet: top bar */}
      <header className="pt-safe sticky top-0 z-30 border-b border-line bg-white/95 backdrop-blur lg:hidden">
        <div className="flex h-14 items-center justify-between gap-3 px-4">
          <div className="flex min-w-0 items-center gap-2">
            <Logo size={26} />
            <span className="text-base font-bold">CardioXAI</span>
            <ModelStatus health={health} compact />
          </div>
          <div className="relative" ref={menuRef}>
            <button onClick={() => setMenu((m) => !m)} aria-expanded={menu} aria-haspopup="menu" aria-label="Account menu"
              className="grid size-10 place-items-center rounded-full bg-brand-600 text-xs font-bold text-white">
              {initials(user?.name)}
            </button>
            {menu && (
              <div role="menu" className="absolute right-0 top-12 w-64 rounded-xl border border-line bg-white p-2 shadow-lg">
                <div className="px-3 py-2">
                  <p className="truncate text-sm font-semibold">{user?.name}</p>
                  <p className="truncate text-xs text-muted">{user?.email}</p>
                  <div className="mt-2"><ModelStatus health={health} /></div>
                </div>
                <button role="menuitem" onClick={() => nav('/account')} className="flex min-h-11 w-full items-center gap-2 rounded-lg px-3 text-sm font-medium hover:bg-ground">
                  <KeyRound className="size-4" aria-hidden="true" /> Change password
                </button>
                <button role="menuitem" onClick={signOut} className="flex min-h-11 w-full items-center gap-2 rounded-lg px-3 text-sm font-medium hover:bg-ground">
                  <LogOut className="size-4" aria-hidden="true" /> Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <div className="lg:pl-64">
        <main id="main" className="mx-auto max-w-6xl px-4 pb-28 pt-5 sm:px-6 sm:pt-6 lg:px-8 lg:pb-10 lg:pt-8">{children}</main>
        <footer className="mx-auto hidden max-w-6xl px-8 pb-8 text-xs text-muted lg:block">
          Decision support, not diagnosis. The treating clinician makes the final decision. No patient name, phone or ID is stored.
        </footer>
      </div>

      {/* Phone / tablet: bottom tab bar */}
      <nav aria-label="Main" className="pb-safe fixed inset-x-0 bottom-0 z-30 border-t border-line bg-white/95 backdrop-blur lg:hidden">
        <div className="mx-auto flex max-w-xl">
          {links.map(({ to, short, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}
              className={({ isActive }) => `flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] font-medium ${isActive ? 'text-brand-600' : 'text-muted'}`}>
              {({ isActive }) => (<>
                <span className={`grid h-7 w-12 place-items-center rounded-full ${isActive ? 'bg-brand-50' : ''}`}><Icon className="size-5" aria-hidden="true" /></span>
                {short}
              </>)}
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  )
}
