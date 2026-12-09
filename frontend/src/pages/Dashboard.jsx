import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ClipboardPlus } from 'lucide-react'
import { api, pct } from '../api'
import { useAuth } from '../auth'
import { BandBadge, PageHeader, Spinner } from '../components/ui'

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
  useEffect(() => {
    api.predictions(6).then(setRecent).catch(() => setRecent({ items: [], total: 0 }))
    api.info().then(setInfo).catch(() => {})
  }, [])
  return (
    <div className="space-y-6">
      <PageHeader title={`Welcome, ${user.name}`}
        actions={<Link to="/assess" className="btn-primary"><ClipboardPlus className="size-4" aria-hidden="true" /> New assessment</Link>}>
        Screen adults for coronary heart disease from 22 low-cost questions and see why the model decided as it did.
      </PageHeader>
      {info?.demo && (
        <p className="rounded-xl border border-[#f5d9a8] bg-mod-bg px-4 py-3 text-sm text-mod">
          Demo model loaded ({info.data_source}). Its scores are for testing the app only. Deploy the model trained on BRFSS 2024 before any study.
        </p>
      )}
      <section className="card">
        <h2 className="text-base font-bold">How an assessment works</h2>
        <ol className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {STEPS.map(([t, d], i) => (
            <li key={t} className="rounded-xl bg-ground p-4">
              <p className="text-xs font-bold text-brand-600">Step {i + 1}</p>
              <p className="mt-1 text-sm font-semibold">{t}</p>
              <p className="mt-1 text-xs leading-relaxed text-muted">{d}</p>
            </li>
          ))}
        </ol>
      </section>
      <section className="card">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-base font-bold">Recent assessments</h2>
          {recent && <Link to="/history" className="text-sm font-semibold text-brand-600 hover:underline">All {recent.total}</Link>}
        </div>
        {!recent ? <div className="mt-4"><Spinner /></div> : recent.items.length === 0 ? (
          <p className="mt-3 text-sm text-muted">No assessments yet. Start with “New assessment”; the “Fill sample patient” button helps for a first try.</p>
        ) : (
          <ul className="mt-3 divide-y divide-line">
            {recent.items.map((r) => (
              <li key={r.id}>
                <Link to={`/predictions/${r.id}`} className="flex min-h-12 flex-wrap items-center justify-between gap-3 py-2 hover:bg-ground">
                  <span className="text-sm font-medium">#{r.id} · {new Date(r.created_at).toLocaleString()}</span>
                  <span className="flex items-center gap-3 text-sm"><strong className="tabular-nums">{pct(r.risk)}</strong><BandBadge band={r.band} /></span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
