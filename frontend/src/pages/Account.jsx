import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { KeyRound } from 'lucide-react'
import { api, token } from '../api'
import { useAuth } from '../auth'
import { ErrorNote, PageHeader } from '../components/ui'

export default function Account() {
  const { user, setUser } = useAuth()
  const nav = useNavigate()
  const [f, setF] = useState({ current: '', next: '', confirm: '' })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [ok, setOk] = useState(false)
  const set = (k) => (e) => { setF({ ...f, [k]: e.target.value }); setErr(''); setOk(false) }

  const submit = async (e) => {
    e.preventDefault()
    if (f.next.length < 8) { setErr('The new password must have at least 8 characters.'); return }
    if (f.next !== f.confirm) { setErr('The two new passwords do not match.'); return }
    setBusy(true)
    try {
      const was = user.must_change_password
      const r = await api.changePassword(f.current, f.next)
      token.set(r.access_token)
      setUser(r.user)
      setF({ current: '', next: '', confirm: '' })
      setOk(true)
      if (was) nav('/', { replace: true })
    } catch (e2) {
      setErr(e2.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="max-w-xl space-y-5">
      <PageHeader title="Account">{user.name} · {user.email}{user.hospital ? ` · ${user.hospital}` : ''}</PageHeader>
      {user.must_change_password && (
        <p className="rounded-xl border border-[#f5d9a8] bg-mod-bg px-4 py-3 text-sm text-mod" role="alert">
          You signed in with a temporary password from the admin. Choose a new password to continue.
        </p>
      )}
      <form onSubmit={submit} className="card space-y-4" aria-labelledby="pw-h">
        <h2 id="pw-h" className="flex items-center gap-2 text-base font-bold"><KeyRound className="size-4" aria-hidden="true" /> Change password</h2>
        <label className="block text-sm font-medium">{user.must_change_password ? 'Temporary password' : 'Current password'}
          <input className="field mt-1.5" type="password" autoComplete="current-password" required value={f.current} onChange={set('current')} />
        </label>
        <label className="block text-sm font-medium">New password <span className="font-normal text-muted">(8+ characters)</span>
          <input className="field mt-1.5" type="password" autoComplete="new-password" minLength={8} required value={f.next} onChange={set('next')} />
        </label>
        <label className="block text-sm font-medium">Confirm new password
          <input className="field mt-1.5" type="password" autoComplete="new-password" minLength={8} required value={f.confirm} onChange={set('confirm')} />
        </label>
        <ErrorNote>{err}</ErrorNote>
        {ok && <p className="text-sm font-semibold text-[#166534]" role="status">Password changed.</p>}
        <button className="btn-primary w-full sm:w-auto" disabled={busy}>{busy ? 'Saving…' : 'Save new password'}</button>
      </form>
    </div>
  )
}
