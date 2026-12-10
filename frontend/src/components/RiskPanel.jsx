import { AlertTriangle, Info } from 'lucide-react'
import { pct } from '../api'
import { BAND, BandBadge } from './ui'

export function RiskPanel({ p }) {
  const u = p.uncertainty
  const b = BAND[p.band] || BAND.low
  const max = Math.max(0.5, Math.ceil((Math.max(p.risk, u.interval_high) * 1.15) * 10) / 10)
  const x = (v) => `${Math.min(100, (v / max) * 100)}%`
  return (
    <section className="card" aria-labelledby="risk-h">
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div>
          <h2 id="risk-h" className="label">Estimated risk of coronary heart disease or heart attack</h2>
          <div className="mt-2 flex flex-wrap items-baseline gap-3">
            <span className={`text-4xl font-bold leading-none sm:text-5xl ${b.text}`}>{pct(p.risk)}</span>
            <BandBadge band={p.band} />
          </div>
          <p className="mt-3 max-w-xl text-sm text-muted">
            Among {u.neighbours} validation patients with a similar predicted risk, <strong className="text-ink">{pct(u.observed_rate)}</strong> had
            the disease (90% interval {pct(u.interval_low)}–{pct(u.interval_high)}). Model confidence: <strong className="text-ink">{u.confidence}</strong>.
          </p>
        </div>
        <div className={`w-full rounded-xl p-4 sm:max-w-sm ${b.bg}`}>
          <p className={`label ${b.text}`}>Suggested next step</p>
          <p className="mt-1 text-sm leading-relaxed">{p.action}</p>
        </div>
      </div>

      <div className="mt-6" aria-hidden="true">
        <div className="relative h-9">
          <div className="absolute inset-x-0 top-3.5 h-2.5 rounded-full bg-[#edf1f5]" />
          <div className="absolute top-3.5 h-2.5 rounded-full bg-brand-100"
            style={{ left: x(u.interval_low), width: `calc(${x(u.interval_high)} - ${x(u.interval_low)})` }} />
          <div className="absolute inset-y-0 border-l-2 border-dashed border-mod" style={{ left: x(p.threshold) }} />
          <div className="absolute inset-y-0 border-l-2 border-dashed border-high" style={{ left: x(0.2) }} />
          <div className="absolute top-1.5 h-6 w-1.5 -translate-x-1/2 rounded bg-ink" style={{ left: x(p.risk) }} />
        </div>
        <div className="flex justify-between text-xs text-muted"><span>0%</span><span>{Math.round(max * 100)}%</span></div>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted">
          <span className="inline-flex items-center gap-1.5"><span className="h-3 w-1.5 rounded bg-ink" />This patient {pct(p.risk)}</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-2 w-4 rounded-full bg-brand-100" />Similar patients {pct(u.interval_low)}–{pct(u.interval_high)}</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-3 border-l-2 border-dashed border-mod" />Screening threshold {pct(p.threshold)}</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-3 border-l-2 border-dashed border-high" />High risk 20%</span>
        </div>
      </div>
      <p className="sr-only">Risk {pct(p.risk)}, screening threshold {pct(p.threshold)}, high-risk line 20%.</p>

      <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted">
        <span className="inline-flex items-center gap-1.5"><Info className="size-4" aria-hidden="true" />
          Base models differ by {pct(u.model_spread)} for this patient</span>
        {u.refer && <span className="inline-flex items-center gap-1.5 font-semibold text-high">
          <AlertTriangle className="size-4" aria-hidden="true" /> Refer to cardiologist</span>}
      </div>
      {u.unusual_inputs?.length > 0 && (
        <p className="mt-3 rounded-lg bg-mod-bg px-3 py-2 text-sm text-mod">
          Unusual inputs, outside the range most training patients had: {u.unusual_inputs.join(', ')}. Treat this estimate with care.
        </p>
      )}
    </section>
  )
}

export function AttentionPanel({ attention }) {
  const max = Math.max(...attention.weights.map((w) => w.weight), 0.01)
  return (
    <section className="card" aria-labelledby="att-h">
      <h2 id="att-h" className="text-base font-bold">Which model the system trusted</h2>
      <p className="mt-1 text-sm text-muted">Patient-specific attention weights of the meta-learner. Each model's own risk estimate is shown on the right.</p>
      <ul className="mt-4 space-y-3">
        {attention.weights.map((w) => (
          <li key={w.model}>
            <div className="mb-1 flex justify-between gap-3 text-sm">
              <span>{w.label}{w.deep && <span className="ml-2 rounded bg-brand-50 px-1.5 py-0.5 text-[11px] font-semibold text-brand-700">deep</span>}</span>
              <span className="tabular-nums"><strong>{w.weight.toFixed(3)}</strong> <span className="text-muted">· {pct(w.probability)}</span></span>
            </div>
            <div className="bar-track"><div className="h-full rounded-full bg-brand-600" style={{ width: `${(w.weight / max) * 100}%` }} /></div>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-sm text-muted">Deep models' share of the weight: <strong className="text-ink">{pct(attention.deep_share, 0)}</strong></p>
    </section>
  )
}
