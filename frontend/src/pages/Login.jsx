import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { ErrorNote, Logo } from '../components/ui'

export default function Login() {
  const { user, login } = useAuth()
  const nav = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  if (user) return <Navigate to="/" replace />

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      await login(email, password)
      nav('/')
    } catch (e2) {
      setErr(e2.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden flex-col justify-between bg-brand-900 p-12 text-[#e6eef5] lg:flex">
        <p className="flex items-center gap-2.5 text-lg font-bold text-white"><Logo size={30} light /> CardioXAI</p>
        <div>
          <h1 className="text-4xl font-bold leading-tight text-white">Screen early. Explain every prediction.</h1>
          <p className="mt-4 max-w-md text-[#cfe3f2]">
            A hybrid TabICLv2–TabM attention stack estimates coronary heart disease risk from 22 low-cost questions,
            then shows why, how certain it is, and what could lower it.
          </p>
        </div>
        <p className="text-sm text-[#9cc3e0]">PhD research tool · Godavari Global University</p>
      </section>
      <section className="flex flex-col items-center justify-center gap-6 p-5 sm:p-8">
        <div className="flex flex-col items-center text-center lg:hidden">
          <span className="grid size-16 place-items-center rounded-2xl bg-brand-600 shadow-sm"><Logo size={36} light /></span>
          <p className="mt-3 text-2xl font-bold">CardioXAI</p>
          <p className="mt-1 max-w-xs text-sm text-muted">Explainable early heart disease screening for clinicians</p>
        </div>
        <form onSubmit={submit} className="card w-full max-w-sm space-y-4 p-5 sm:p-6" aria-labelledby="signin">
          <h2 id="signin" className="text-xl font-bold">Doctor sign-in</h2>
          <p className="text-sm text-muted">Accounts are created by the hospital admin.</p>
          <label className="block text-sm font-medium">Email
            <input className="field mt-1.5" type="email" autoComplete="username" required value={email}
              onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="block text-sm font-medium">Password
            <input className="field mt-1.5" type="password" autoComplete="current-password" required value={password}
              onChange={(e) => setPassword(e.target.value)} />
          </label>
          <ErrorNote>{err}</ErrorNote>
          <button className="btn-primary w-full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        </form>
        <p className="max-w-sm text-center text-xs text-muted">Decision support, not diagnosis. PhD research tool, Godavari Global University.</p>
      </section>
    </div>
  )
}
