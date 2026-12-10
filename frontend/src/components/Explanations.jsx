import { useEffect, useState } from 'react'
import { CheckCircle2, CircleDashed } from 'lucide-react'
import { api, pct } from '../api'
import { ErrorNote, Spinner } from './ui'

const Pending = ({ status, what, onRetry }) => status === 'failed'
  ? <div className="space-y-3"><ErrorNote>The {what} could not be computed.</ErrorNote>
      <button className="btn-secondary" onClick={onRetry}>Try again</button></div>
  : <Spinner label={`Computing ${what}…`} />

export function FactorsPanel({ p, onRetry }) {
  const ex = p.explanation
  return (
    <section className="card" aria-labelledby="f-h">
      <h2 id="f-h" className="text-base font-bold">Which factors moved the risk</h2>
      <p className="mt-1 text-sm text-muted">SHAP contributions in log-odds, compared with an average adult. Orange raises the risk, blue lowers it.</p>
      {p.explanation_status !== 'done' ? <div className="mt-4"><Pending status={p.explanation_status} what="SHAP and LIME explanations" onRetry={onRetry} /></div> : (() => {
        const max = Math.max(...ex.factors.map((f) => Math.abs(f.contribution)), 0.01)
        return (
          <ul className="mt-4 space-y-3">
            {ex.factors.map((f) => (
              <li key={f.feature}>
                <div className="mb-1 flex justify-between gap-3 text-sm">
                  <span>{f.label} <span className="text-muted">· {f.value}</span></span>
                  <strong className={`tabular-nums ${f.contribution >= 0 ? 'text-up' : 'text-down'}`}>
                    {f.contribution >= 0 ? '+' : '−'}{Math.abs(f.contribution).toFixed(2)}
                  </strong>
                </div>
                <div className="bar-track"><div className={`h-full rounded-full ${f.contribution >= 0 ? 'bg-up' : 'bg-down'}`}
                  style={{ width: `${(Math.abs(f.contribution) / max) * 100}%` }} /></div>
              </li>
            ))}
          </ul>
        )
      })()}
      {ex?.explained_model === 'full stack' && <p className="mt-3 text-xs text-muted">Explanation computed on the full deployed TabICLv2–TabM attention stack.</p>}
      {ex?.explained_model === 'surrogate' && <p className="mt-3 text-xs text-muted">Explanation computed on the CatBoost base model for speed on this CPU server. The risk itself always comes from the full TabICLv2–TabM stack.</p>}
    </section>
  )
}

export function ReliabilityPanel({ p }) {
  if (p.explanation_status !== 'done') return null
  const r = p.explanation.reliability
  const color = r.level === 'high' ? 'text-[#166534]' : r.level === 'moderate' ? 'text-mod' : 'text-high'
  const label = (n) => n.replaceAll('_', ' ')
  return (
    <section className="card" aria-labelledby="rel-h">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="rel-h" className="text-base font-bold">Explanation reliability</h2>
        <span className={`text-lg font-bold ${color}`}>{pct(r.score, 0)} · {r.level}</span>
      </div>
      <p className="mt-1 text-sm text-muted">
        {r.overlap} of the top {r.top_k} factors agree between SHAP and LIME ({r.sign_agreement} with the same direction).
        Rank correlation over all 22 factors: {r.rank_correlation.toFixed(2)}.
      </p>
      <div className="mt-4 grid gap-4 sm:grid-cols-2 text-sm">
        {[['SHAP top 5', r.shap_top], ['LIME top 5', r.lime_top]].map(([t, list]) => (
          <div key={t}>
            <p className="label">{t}</p>
            <ol className="mt-1 list-decimal space-y-0.5 pl-5">
              {list.map((n) => <li key={n} className={r.shap_top.includes(n) && r.lime_top.includes(n) ? 'font-semibold' : 'text-muted'}>{label(n)}</li>)}
            </ol>
          </div>
        ))}
      </div>
    </section>
  )
}

export function CounterfactualPanel({ p, onRetry }) {
  const cf = p.counterfactuals
  return (
    <section className="card" aria-labelledby="cf-h">
      <h2 id="cf-h" className="text-base font-bold">What could lower the risk</h2>
      <p className="mt-1 text-sm text-muted">
        DiCE counterfactuals. Only modifiable factors change, and only in the healthy direction; age, sex, income, education
        and diagnosed conditions stay fixed. Every option is re-scored by the full model. Use them as discussion points, not targets.
      </p>
      {p.counterfactual_status !== 'done' ? <div className="mt-4"><Pending status={p.counterfactual_status} what="counterfactuals" onRetry={onRetry} /></div> : (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          {cf.sets.map((s) => (
            <div key={s.set} className="rounded-xl border border-line p-4">
              <p className="label">{s.set === 'lifestyle' ? 'Lifestyle factors only' : 'Lifestyle + health status + access'}</p>
              {s.counterfactuals.length === 0 ? <p className="mt-2 text-sm text-muted">{s.note}</p> : (
                <>
                  <p className="mt-1 text-xs text-muted">Target reached: {s.target}</p>
                  <ul className="mt-3 space-y-3">
                    {s.counterfactuals.map((c, i) => (
                      <li key={i} className="rounded-lg bg-ground p-3 text-sm">
                        <ul className="space-y-0.5">
                          {c.changes.map((ch) => <li key={ch.feature}>{ch.label}: <span className="text-muted">{ch.from}</span> → <strong>{ch.to}</strong></li>)}
                        </ul>
                        <p className="mt-2 flex flex-wrap items-center gap-2">
                          Risk {pct(cf.risk_before)} → <strong>{pct(c.risk_after)}</strong>
                          <span className="text-muted">({pct(c.relative_reduction, 0)} lower)</span>
                          {c.below_threshold
                            ? <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#166534]"><CheckCircle2 className="size-3.5" aria-hidden="true" /> below threshold</span>
                            : <span className="inline-flex items-center gap-1 text-xs font-semibold text-mod"><CircleDashed className="size-3.5" aria-hidden="true" /> still above threshold</span>}
                        </p>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

const LANGS = [{ code: 'en', name: 'English' }, { code: 'te', name: 'తెలుగు' }, { code: 'or', name: 'ଓଡ଼ିଆ' }]

export function PatientTextPanel({ p }) {
  const [lang, setLang] = useState('en')
  const [text, setText] = useState(null)
  const ready = p.explanation_status === 'done'
  const cfDone = p.counterfactual_status
  useEffect(() => {
    if (!ready) return
    let alive = true
    api.patientText(p.id, lang).then((t) => alive && setText(t)).catch(() => alive && setText(null))
    return () => { alive = false }
  }, [p.id, lang, ready, cfDone])
  return (
    <section className="card" aria-labelledby="pt-h">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="pt-h" className="text-base font-bold">Explanation for the patient</h2>
        <div role="group" aria-label="Language" className="flex gap-1.5">
          {LANGS.map((l) => (
            <button key={l.code} type="button" onClick={() => setLang(l.code)} aria-pressed={lang === l.code}
              className={lang === l.code ? 'btn-primary' : 'btn-secondary'}>{l.name}</button>
          ))}
        </div>
      </div>
      {!ready ? <div className="mt-4"><Spinner label="Waiting for explanations…" /></div> : (
        <>
          <p className="mt-4 text-base leading-8" lang={lang}>{text?.text ?? '…'}</p>
          {text?.draft_translation && <p className="mt-2 text-xs text-muted">Draft translation. Have a native speaker review the wording before clinical use.</p>}
        </>
      )}
    </section>
  )
}
