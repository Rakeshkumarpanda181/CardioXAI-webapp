import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight, ClipboardPlus, FlaskConical } from 'lucide-react'
import { api, pct } from '../api'
import { useAuth } from '../auth'
import { BandBadge, fmtDateTime, PageHeader, Spinner } from '../components/ui'

const STEPS = [
  ['Enter 22 answers', 'Chronic conditions, lifestyle, health status and demographics. No identifiers.'],
  ['Get the risk', 'Six models score the patient; the attention meta-learner combines them.'],
  ['Read the explanation', 'Main factors, trusted models, reliability and uncertainty.'],
  ['Discuss what could change', 'DiCE options on modifiable factors, in the patient’s language.'],
  ['Record feedback', 'Trust, usefulness and the confirmed diagnosis after tests.'],
]

export default function Dashboard() {
  const { user } = useAuth()
  const [recent, setRecent] = useState(null)
  const [info, setInfo] = useState(null)
  const [waiting, setWaiting] = useState(null)
  useEffect(() => {
    api.predictions(1, 0, { diagnosis: 'unknown' }).then((d) => setWaiting(d.total)).catch(() => {})
    api.predictions(6).then(setRecent).catch(() => setRecent({ items: [], total: 0 }))
    api.info().then(setInfo).catch(() => {})
  }, [])
  return (
    <div className="space-y-5 sm:space-y-6">
      <PageHeader title={`Welcome, ${user.name}`}
        actions={<Link to="/assess" className="btn-primary"><ClipboardPlus className="size-4" aria-hidden="true" /> New assessment</Link>}>
        Screen adults for coronary heart disease from 22 low-cost questions and see why the model decided as it did.
      </PageHeader>

      {info?.demo && (
        <p className="rounded-xl border border-[#f5d9a8] bg-mod-bg px-4 py-3 text-sm text-mod">
          A demo model trained on synthetic data is loaded. Its scores are for testing the app only.
        </p>
      )}

      {waiting > 0 && (
        <Link to="/history" state={{ diagnosis: 'unknown' }}
          className="card flex items-center gap-3 border-brand-100 hover:bg-brand-50">
          <span className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-700"><FlaskConical className="size-5" aria-hidden="true" /></span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold">{waiting} assessment{waiting === 1 ? '' : 's'} waiting for a confirmed diagnosis</p>
            <p className="text-xs text-muted">Add the test result once it is back. It is what validates the model in this hospital.</p>
          </div>
          <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden="true" />
        </Link>
      )}

      <div className="grid gap-5 lg:grid-cols-5">
        <section className="card lg:col-span-3" aria-labelledby="recent-h">
          <div className="flex items-baseline justify-between gap-2">
            <h2 id="recent-h" className="text-base font-bold">Recent assessments</h2>
            {recent?.total > 0 && <Link to="/history" className="text-sm font-semibold text-brand-600 hover:underline">View all {recent.total}</Link>}
          </div>
          {!recent ? <div className="mt-4"><Spinner /></div> : recent.items.length === 0 ? (
            <div className="mt-4 rounded-xl bg-ground p-5 text-center">
              <p className="text-sm text-muted">No assessments yet.</p>
              <Link to="/assess" className="btn-primary mt-3">Start the first one</Link>
            </div>
          ) : (
            <ul className="mt-2 divide-y divide-line">
              {recent.items.map((r) => (
                <li key={r.id}>
                  <Link to={`/predictions/${r.id}`} className="-mx-2 flex min-h-14 items-center gap-3 rounded-lg px-2 py-2 hover:bg-ground">
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold">Assessment #{r.id}</p>
                      <p className="text-xs text-muted">{fmtDateTime(r.created_at)}</p>
                    </div>
                    <strong className="tabular-nums">{pct(r.risk)}</strong>
                    <BandBadge band={r.band} />
                    <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden="true" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card lg:col-span-2" aria-labelledby="how-h">
          <h2 id="how-h" className="text-base font-bold">How an assessment works</h2>
          <ol className="mt-3 space-y-3">
            {STEPS.map(([t, d], i) => (
              <li key={t} className="flex gap-3">
                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-brand-50 text-xs font-bold text-brand-700">{i + 1}</span>
                <div>
                  <p className="text-sm font-semibold">{t}</p>
                  <p className="text-xs leading-relaxed text-muted">{d}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </div>
  )
}
