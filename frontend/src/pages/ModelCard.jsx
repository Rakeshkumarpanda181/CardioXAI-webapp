import { useEffect, useState } from 'react'
import { api, pct } from '../api'
import { ErrorNote, PageHeader, Spinner } from '../components/ui'

const f3 = (v) => (v == null ? '—' : v.toFixed(3))
const f4 = (v) => (v == null ? '—' : v.toFixed(4))

export default function ModelCard() {
  const [m, setM] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { api.info().then(setM).catch((e) => setErr(e.message)) }, [])
  if (err) return <ErrorNote>{err}</ErrorNote>
  if (!m) return <Spinner />
  const rows = ['attention_stack', 'simple_average', ...(m.models || [])].filter((k) => m.metrics?.[k])
  const label = (k) => (k === 'attention_stack' ? 'Attention stack (deployed)' : k === 'simple_average' ? 'Simple average' : m.model_labels[k] || k)
  return (
    <div className="space-y-5">
      <PageHeader title="About the model">{m.name} · version {m.version} · trained {m.created?.slice(0, 10)}</PageHeader>
      {m.demo && <p className="rounded-xl bg-mod-bg px-4 py-3 text-sm text-mod">This is a demo model ({m.data_source}). Its numbers are not research results.</p>}
      <section className="card">
        <h2 className="text-base font-bold">Data and design</h2>
        <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div><dt className="label">Data</dt><dd className="mt-1">{m.data_source}</dd></div>
          <div><dt className="label">Training / test adults</dt><dd className="mt-1">{m.n_train?.toLocaleString()} / {m.n_test?.toLocaleString()}</dd></div>
          <div><dt className="label">Prevalence (train)</dt><dd className="mt-1">{m.prevalence_train != null ? pct(m.prevalence_train, 2) : '—'}</dd></div>
          <div><dt className="label">Screening threshold</dt><dd className="mt-1">{m.threshold != null ? pct(m.threshold) : '—'} (Youden, out-of-fold)</dd></div>
        </dl>
        <p className="mt-4 text-sm text-muted">Base learners: {(m.models || []).map((k) => m.model_labels[k]).join(', ')}. Five-fold out-of-fold stacking; the attention meta-learner gives each base model a patient-specific weight.</p>
      </section>
      <section className="card overflow-x-auto">
        <h2 className="text-base font-bold">Performance on the hold-out test set</h2>
        <table className="mt-3 w-full min-w-[760px] text-sm">
          <thead className="text-left text-muted"><tr className="border-b border-line">
            {['Model', 'AUROC (95% CI)', 'AUPRC', 'Recall', 'Specificity', 'MCC', 'Brier', 'Cal. slope'].map((h) => <th key={h} className="py-2 pr-4 font-semibold">{h}</th>)}
          </tr></thead>
          <tbody>
            {rows.map((k) => {
              const r = m.metrics[k]
              return (
                <tr key={k} className={`border-b border-line last:border-0 ${k === 'attention_stack' ? 'font-semibold' : ''}`}>
                  <td className="py-2 pr-4">{label(k)}</td>
                  <td className="py-2 pr-4 tabular-nums">{f4(r.auroc)}{r.auroc_ci ? ` (${f3(r.auroc_ci[0])}–${f3(r.auroc_ci[1])})` : ''}</td>
                  <td className="py-2 pr-4 tabular-nums">{f3(r.auprc)}</td>
                  <td className="py-2 pr-4 tabular-nums">{pct(r.recall)}</td>
                  <td className="py-2 pr-4 tabular-nums">{pct(r.specificity)}</td>
                  <td className="py-2 pr-4 tabular-nums">{f3(r.mcc)}</td>
                  <td className="py-2 pr-4 tabular-nums">{f4(r.brier)}</td>
                  <td className="py-2 pr-4 tabular-nums">{f3(r.calibration_slope)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </section>
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="card">
          <h2 className="text-base font-bold">Fairness on the test set</h2>
          <table className="mt-3 w-full text-sm">
            <thead className="text-left text-muted"><tr className="border-b border-line">{['Group', 'n', 'Prevalence', 'AUROC', 'Recall'].map((h) => <th key={h} className="py-2 pr-3 font-semibold">{h}</th>)}</tr></thead>
            <tbody>
              {Object.entries(m.fairness || {}).flatMap(([, groups]) => Object.entries(groups)).map(([g, v]) => (
                <tr key={g} className="border-b border-line last:border-0">
                  <td className="py-2 pr-3 capitalize">{g}</td>
                  {v ? <><td className="py-2 pr-3">{v.n}</td><td className="py-2 pr-3">{pct(v.prevalence)}</td><td className="py-2 pr-3">{f3(v.auroc)}</td><td className="py-2 pr-3">{pct(v.recall)}</td></>
                    : <td colSpan={4} className="py-2 text-muted">Too few cases</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card">
          <h2 className="text-base font-bold">Limitations</h2>
          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm">{(m.limitations || []).map((l) => <li key={l}>{l}</li>)}</ul>
          <p className="mt-4 text-sm text-muted">Mean attention weight on the test set: {Object.entries(m.attention_mean || {}).map(([k, v]) => `${m.model_labels[k]} ${v.toFixed(3)}`).join(' · ')}</p>
        </section>
      </div>
    </div>
  )
}
