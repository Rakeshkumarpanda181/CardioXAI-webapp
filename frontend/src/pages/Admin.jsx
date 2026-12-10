import { useEffect, useState } from 'react'
import { Download, KeyRound, ScrollText, UserPlus } from 'lucide-react'
import { api, download, pct } from '../api'
import { useAuth } from '../auth'
import { ErrorNote, fmtDateTime, PageHeader, Spinner, Stat } from '../components/ui'

const f2 = (v) => (v == null ? '—' : v.toFixed(2))
const f3 = (v) => (v == null ? '—' : v.toFixed(3))

function PerDay({ data }) {
  if (!data?.length) return <p className="text-sm text-muted">No assessments yet.</p>
  const max = Math.max(...data.map((d) => d.count), 1)
  return (
    <div className="flex h-32 items-end gap-1" role="img" aria-label={`Assessments per day, last ${data.length} days with activity`}>
      {data.map((d) => (
        <div key={d.date} className="flex flex-1 flex-col items-center gap-1">
          <span className="text-[11px] tabular-nums text-muted">{d.count}</span>
          <div className="w-full max-w-8 rounded-t bg-brand-600" style={{ height: `${(d.count / max) * 88}px` }} />
          <span className="text-[10px] text-muted">{d.date.slice(5)}</span>
        </div>
      ))}
    </div>
  )
}

const ACTION = {
  login_ok: 'Signed in', login_failed: 'Failed sign-in', predict: 'New assessment', report_pdf: 'Downloaded PDF report',
  export_csv: 'Exported CSV', doctor_added: 'Added account', doctor_updated: 'Changed account',
  temp_password_set: 'Set temporary password', reset_requested: 'Requested password reset', password_changed: 'Changed password', delete_prediction: 'Deleted assessment',
}

function ActivityLog() {
  const [rows, setRows] = useState(null)
  const [open, setOpen] = useState(false)
  useEffect(() => { if (open && !rows) api.audit(100).then(setRows).catch(() => setRows([])) }, [open, rows])
  return (
    <details className="card" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="flex cursor-pointer list-none items-center gap-2 text-base font-bold">
        <ScrollText className="size-4" aria-hidden="true" /> Activity log <span className="text-sm font-normal text-muted">(last 100 actions)</span>
      </summary>
      {open && (!rows ? <div className="mt-3"><Spinner /></div> : rows.length === 0 ? <p className="mt-3 text-sm text-muted">No activity yet.</p> : (
        <ul className="mt-3 divide-y divide-line text-sm">
          {rows.map((a) => (
            <li key={a.id} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 py-2">
              <span className={`font-semibold ${a.action === 'login_failed' ? 'text-high' : ''}`}>{ACTION[a.action] || a.action}</span>
              <span className="text-muted">{a.doctor || a.target || '—'}{a.doctor && a.target ? ` · ${a.target}` : ''}</span>
              <span className="ml-auto text-xs text-muted">{fmtDateTime(a.at)}</span>
            </li>
          ))}
        </ul>
      ))}
    </details>
  )
}

function ResetRequests() {
  const [list, setList] = useState(null)
  const [pw, setPw] = useState({})
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const load = () => api.resetRequests().then(setList).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [])
  const setTemp = async (r) => {
    setMsg(''); setErr('')
    try { const x = await api.setTempPassword(r.id, pw[r.id] || ''); setMsg(x.message); setPw({ ...pw, [r.id]: '' }); load() } catch (e) { setErr(e.message) }
  }
  const dismiss = async (r) => { setMsg(''); setErr(''); try { await api.dismissReset(r.id); load() } catch (e) { setErr(e.message) } }
  if (!list) return null
  return (
    <section className="card space-y-3" aria-labelledby="reset-h">
      <h2 id="reset-h" className="flex items-center gap-2 text-base font-bold">
        <KeyRound className="size-4" aria-hidden="true" /> Password reset requests
        {list.length > 0 && <span className="rounded-full bg-high px-2 py-0.5 text-xs font-bold text-white">{list.length}</span>}
      </h2>
      {list.length === 0 ? <p className="text-sm text-muted">No open requests.</p> : (
        <>
          <p className="text-sm text-muted">Confirm the doctor's identity, set a temporary password and give it to them in person. They must choose a new one after signing in.</p>
          <ul className="divide-y divide-line">
            {list.map((r) => (
              <li key={r.id} className="flex flex-col gap-3 py-3 lg:flex-row lg:items-center">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold">{r.name}</p>
                  <p className="truncate text-xs text-muted">{r.email}{r.hospital ? ` · ${r.hospital}` : ''} · requested {fmtDateTime(r.created_at)}</p>
                </div>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input className="field sm:w-60" type="text" autoComplete="off" placeholder="Temporary password (8+)" aria-label={`Temporary password for ${r.name}`}
                    minLength={8} value={pw[r.id] || ''} onChange={(e) => setPw({ ...pw, [r.id]: e.target.value })} />
                  <button className="btn-primary" disabled={(pw[r.id] || '').length < 8} onClick={() => setTemp(r)}>Set password</button>
                  <button className="btn-secondary" onClick={() => dismiss(r)}>Dismiss</button>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
      {msg && <p className="text-sm font-semibold text-[#166534]" role="status">{msg}</p>}
      <ErrorNote>{err}</ErrorNote>
    </section>
  )
}

function Doctors() {
  const { user } = useAuth()
  const [list, setList] = useState(null)
  const [form, setForm] = useState({ name: '', email: '', hospital: '', role: 'doctor', password: '' })
  const [msg, setMsg] = useState('')
  const load = () => api.doctors().then(setList).catch((e) => setMsg(e.message))
  useEffect(() => { load() }, [])
  const add = async (e) => {
    e.preventDefault()
    setMsg('')
    try { await api.addDoctor(form); setForm({ name: '', email: '', hospital: '', role: 'doctor', password: '' }); load(); setMsg('added') } catch (e2) { setMsg(e2.message) }
  }
  const toggle = async (d) => { try { await api.updateDoctor(d.id, { is_active: !d.is_active }); load() } catch (e) { setMsg(e.message) } }
  return (
    <section className="card space-y-4">
      <h2 className="text-base font-bold">Doctor accounts</h2>
      <form onSubmit={add} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
        <input className="field lg:col-span-1" placeholder="Name" aria-label="Name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <input className="field lg:col-span-1" type="email" placeholder="Email" aria-label="Email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <input className="field lg:col-span-1" placeholder="Hospital" aria-label="Hospital" value={form.hospital} onChange={(e) => setForm({ ...form, hospital: e.target.value })} />
        <select className="field" aria-label="Role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}><option value="doctor">Doctor</option><option value="admin">Admin</option></select>
        <input className="field" type="password" placeholder="Temporary password (8+)" aria-label="Temporary password" minLength={8} required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <button className="btn-primary sm:col-span-2 lg:col-span-1"><UserPlus className="size-4" aria-hidden="true" /> Add</button>
      </form>
      {msg === 'added' ? <p className="text-sm font-semibold text-[#166534]">Account added. Share the temporary password in person.</p> : <ErrorNote>{msg}</ErrorNote>}
      {!list ? <Spinner /> : (
        <>
        <ul className="divide-y divide-line sm:hidden">{list.map((d) => (
          <li key={d.id} className="flex items-center gap-3 py-3">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold">{d.name} <span className="font-normal capitalize text-muted">· {d.role}</span></p>
              <p className="truncate text-xs text-muted">{d.email}{d.hospital ? ` · ${d.hospital}` : ''}</p>
              <p className={`text-xs font-medium ${d.is_active ? 'text-[#166534]' : 'text-high'}`}>{d.is_active ? 'Active' : 'Disabled'}</p>
            </div>
            {d.id !== user.id && <button className="btn-secondary shrink-0" onClick={() => toggle(d)}>{d.is_active ? 'Disable' : 'Enable'}</button>}
          </li>))}
        </ul>
        <div className="hidden overflow-x-auto sm:block">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="text-left text-muted"><tr className="border-b border-line">{['Name', 'Email', 'Hospital', 'Role', 'Status', ''].map((h) => <th key={h} className="py-2 pr-3 font-semibold">{h}</th>)}</tr></thead>
            <tbody>{list.map((d) => (
              <tr key={d.id} className="border-b border-line last:border-0">
                <td className="py-2 pr-3">{d.name}</td><td className="py-2 pr-3">{d.email}</td><td className="py-2 pr-3">{d.hospital || '—'}</td>
                <td className="py-2 pr-3 capitalize">{d.role}</td><td className="py-2 pr-3">{d.is_active ? 'Active' : 'Disabled'}</td>
                <td className="py-2 text-right">{d.id !== user.id && <button className="btn-secondary" onClick={() => toggle(d)}>{d.is_active ? 'Disable' : 'Enable'}</button>}</td>
              </tr>))}
            </tbody>
          </table>
        </div>
        </>
      )}
    </section>
  )
}

export default function Admin() {
  const [s, setS] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { api.stats().then(setS).catch((e) => setErr(e.message)) }, [])
  if (err) return <ErrorNote>{err}</ErrorNote>
  if (!s) return <Spinner />
  const v = s.validation
  return (
    <div className="space-y-5">
      <PageHeader title="Admin and validation study"
        actions={<button className="btn-secondary" onClick={() => download(api.exportCsv(), 'cardioxai-export.csv')}>
          <Download className="size-4" aria-hidden="true" /> Export anonymised CSV</button>}>
        Live results of the hospital study: how the model performs on confirmed diagnoses and how doctors rate it.
      </PageHeader>
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-5">
        <Stat label="Assessments" value={s.predictions} hint={`low ${s.bands.low || 0} · moderate ${s.bands.moderate || 0} · high ${s.bands.high || 0}`} />
        <Stat label="Active doctors" value={s.doctors} />
        <Stat label="Feedback given" value={s.feedback.n} />
        <Stat label="Mean trust (1–5)" value={f2(s.feedback.mean_trust)} hint={`usefulness ${f2(s.feedback.mean_usefulness)}`} />
        <Stat label="Mean reliability" value={s.mean_reliability != null ? pct(s.mean_reliability, 0) : '—'} />
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="card">
          <h2 className="text-base font-bold">Performance on confirmed diagnoses</h2>
          {!v ? <p className="mt-3 text-sm text-muted">No confirmed diagnoses yet. Doctors add them in the feedback form once tests are back.</p> : (
            <>
              <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
                <div><dt className="label">Confirmed patients</dt><dd className="mt-1 text-lg font-bold">{v.n} <span className="text-sm font-normal text-muted">({v.cases} with CHD/MI)</span></dd></div>
                <div><dt className="label">AUROC</dt><dd className="mt-1 text-lg font-bold">{f3(v.auroc)}</dd></div>
                <div><dt className="label">Recall · Specificity</dt><dd className="mt-1 text-lg font-bold">{v.recall != null ? pct(v.recall, 0) : '—'} · {v.specificity != null ? pct(v.specificity, 0) : '—'}</dd></div>
                <div><dt className="label">Mean predicted</dt><dd className="mt-1 text-lg font-bold">{pct(v.mean_predicted)}</dd></div>
                <div><dt className="label">Observed rate</dt><dd className="mt-1 text-lg font-bold">{pct(v.observed_rate)}</dd></div>
              </dl>
              <div className="mt-4 overflow-x-auto"><table className="w-full min-w-[360px] text-sm">
                <thead className="text-left text-muted"><tr className="border-b border-line">{['Group', 'n', 'Cases', 'Recall', 'AUROC'].map((h) => <th key={h} className="py-2 pr-3 font-semibold">{h}</th>)}</tr></thead>
                <tbody>{Object.entries(v.by_group).map(([g, x]) => (
                  <tr key={g} className="border-b border-line last:border-0"><td className="py-2 pr-3 capitalize">{g}</td><td className="py-2 pr-3">{x.n}</td><td className="py-2 pr-3">{x.cases}</td>
                    <td className="py-2 pr-3">{x.recall != null ? pct(x.recall, 0) : '—'}</td><td className="py-2 pr-3">{f3(x.auroc)}</td></tr>))}
                </tbody>
              </table></div>
              <p className="mt-3 text-xs text-muted">Small numbers are unstable; report confidence intervals from the exported CSV in the thesis.</p>
            </>
          )}
        </section>
        <section className="card">
          <h2 className="text-base font-bold">Assessments per day</h2>
          <div className="mt-4"><PerDay data={s.per_day} /></div>
          <p className="mt-4 text-sm text-muted">Factors match the doctor's judgement: yes {s.feedback.factors_agree.yes || 0} · partly {s.feedback.factors_agree.partly || 0} · no {s.feedback.factors_agree.no || 0}</p>
        </section>
      </div>
      <ResetRequests />
      <Doctors />
      <ActivityLog />
    </div>
  )
}
