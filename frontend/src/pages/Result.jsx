import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Download, Plus } from 'lucide-react'
import { api, download } from '../api'
import { CounterfactualPanel, FactorsPanel, PatientTextPanel, ReliabilityPanel } from '../components/Explanations'
import FeedbackForm from '../components/FeedbackForm'
import { AttentionPanel, RiskPanel } from '../components/RiskPanel'
import { ErrorNote, PageHeader, Spinner } from '../components/ui'

const busy = (s) => s === 'pending' || s === 'running'

export default function Result() {
  const { id } = useParams()
  const [p, setP] = useState(null)
  const [schema, setSchema] = useState(null)
  const [err, setErr] = useState('')
  const load = useCallback(() => api.prediction(id).then(setP).catch((e) => setErr(e.message)), [id])

  useEffect(() => { load(); api.schema().then(setSchema).catch(() => {}) }, [load])
  useEffect(() => {
    if (!p || !(busy(p.explanation_status) || busy(p.counterfactual_status))) return
    const t = setTimeout(load, 2500)
    return () => clearTimeout(t)
  }, [p, load])

  const retry = () => api.retry(id).then(setP).catch((e) => setErr(e.message))
  if (err) return <ErrorNote>{err}</ErrorNote>
  if (!p) return <Spinner label="Loading prediction" />

  const options = {}
  schema?.groups.forEach((g) => g.features.forEach((f) => { options[f.name] = f }))
  const show = (name, v) => {
    const f = options[name]
    if (!f) return v
    if (f.kind === 'continuous') return `${v}${f.unit ? ` ${f.unit}` : ''}`
    return f.options.find((o) => o.value === v)?.label ?? v
  }
  return (
    <div className="space-y-5">
      <PageHeader title={`Prediction #${p.id}`}
        actions={<>
          <button className="btn-secondary" onClick={() => download(api.report(p.id), `cardioxai-report-${p.id}.pdf`)}>
            <Download className="size-4" aria-hidden="true" /> PDF report</button>
          <Link to="/assess" className="btn-primary"><Plus className="size-4" aria-hidden="true" /> New assessment</Link>
        </>}>
        {new Date(p.created_at).toLocaleString()} · model {p.model_version}
      </PageHeader>
      <RiskPanel p={p} />
      <div className="grid gap-5 lg:grid-cols-2">
        <FactorsPanel p={p} onRetry={retry} />
        <AttentionPanel attention={p.attention} />
      </div>
      <ReliabilityPanel p={p} />
      <CounterfactualPanel p={p} onRetry={retry} />
      <PatientTextPanel p={p} />
      <FeedbackForm p={p} onSaved={load} />
      <details className="card">
        <summary className="cursor-pointer text-sm font-semibold">Answers entered (22)</summary>
        <dl className="mt-4 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(p.inputs).map(([k, v]) => (
            <div key={k} className="flex justify-between gap-3 border-b border-line py-1">
              <dt className="text-muted">{options[k]?.label ?? k}</dt><dd className="text-right font-medium">{show(k, v)}</dd>
            </div>
          ))}
        </dl>
      </details>
    </div>
  )
}
