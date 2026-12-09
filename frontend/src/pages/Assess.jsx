import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { ErrorNote, PageHeader, Spinner } from '../components/ui'

// A sample adult like patient P4 in the paper (for demos and training sessions).
const SAMPLE = {
  stroke: 0, diabetes: 2, kidney: 0, copd: 0, depression: 0, arthritis: 0, asthma: 0, bmi: 30.1, smoking: 1,
  heavy_alcohol: 0, physical_activity: 1, general_health: 4, physical_health_days: 5, mental_health_days: 0,
  difficulty_walking: 0, health_coverage: 1, cost_barrier: 0, sex: 1, age_group: 11, education: 2, income: 4,
  race_ethnicity: 1,
}

export default function Assess() {
  const nav = useNavigate()
  const [schema, setSchema] = useState(null)
  const [answers, setAnswers] = useState({})
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => { api.schema().then(setSchema).catch((e) => setErr(e.message)) }, [])
  const all = useMemo(() => (schema ? schema.groups.flatMap((g) => g.features) : []), [schema])
  const missing = all.filter((f) => answers[f.name] === undefined || answers[f.name] === '')
  const set = (name, v) => setAnswers((a) => ({ ...a, [name]: v }))

  const submit = async (e) => {
    e.preventDefault()
    if (missing.length) { setErr(`Please answer: ${missing.map((f) => f.label).join(', ')}`); return }
    if (!consent) { setErr('Tick the consent box before running the prediction.'); return }
    setBusy(true)
    setErr('')
    try {
      const body = Object.fromEntries(Object.entries(answers).map(([k, v]) => [k, Number(v)]))
      const p = await api.predict(body)
      nav(`/predictions/${p.id}`)
    } catch (e2) {
      setErr(e2.message)
      setBusy(false)
    }
  }

  if (!schema) return err ? <ErrorNote>{err}</ErrorNote> : <Spinner label="Loading questions" />
  return (
    <form onSubmit={submit} noValidate>
      <PageHeader title="New assessment"
        actions={<button type="button" className="btn-secondary" onClick={() => setAnswers(SAMPLE)}>Fill sample patient</button>}>
        Answer the 22 questions with the patient. Do not enter a name, phone number, Aadhaar or hospital ID.
      </PageHeader>
      <div className="space-y-5">
        {schema.groups.map((g) => (
          <fieldset key={g.name} className="card">
            <legend className="px-1 text-sm font-bold text-brand-700">{g.name}</legend>
            <div className="mt-2 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {g.features.map((f) => (
                <label key={f.name} className="flex flex-col gap-1.5 text-sm font-medium">
                  <span>{f.label}{f.unit && f.kind === 'continuous' ? ` (${f.unit})` : ''}</span>
                  {f.kind === 'continuous' ? (
                    <input className="field" type="number" inputMode="decimal" min={f.min} max={f.max} step={f.step}
                      value={answers[f.name] ?? ''} placeholder={`${f.min}–${f.max}`}
                      onChange={(e) => set(f.name, e.target.value)} />
                  ) : (
                    <select className="field" value={answers[f.name] ?? ''} onChange={(e) => set(f.name, e.target.value)}>
                      <option value="" disabled>Select…</option>
                      {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select>
                  )}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
        <div className="card space-y-4">
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" className="mt-0.5 size-5" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>The patient gave informed consent for this screening, and the hospital's ethics approval covers its use.</span>
          </label>
          <ErrorNote>{err}</ErrorNote>
          <div className="flex flex-wrap items-center gap-3">
            <button className="btn-primary" disabled={busy}>{busy ? 'Running the model…' : 'Run prediction'}</button>
            <span className="text-sm text-muted">{all.length - missing.length} of {all.length} answered</span>
          </div>
        </div>
      </div>
    </form>
  )
}
