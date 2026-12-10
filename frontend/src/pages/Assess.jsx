import { useEffect, useMemo, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Check } from 'lucide-react'
import { api } from '../api'
import { ErrorNote, PageHeader, Spinner } from '../components/ui'

// A sample adult like patient P4 in the paper (for demos and training sessions).
const SAMPLE = {
  stroke: 0, diabetes: 2, kidney: 0, copd: 0, depression: 0, arthritis: 0, asthma: 0, bmi: 30.1, smoking: 1,
  heavy_alcohol: 0, physical_activity: 1, general_health: 4, physical_health_days: 5, mental_health_days: 0,
  difficulty_walking: 0, health_coverage: 1, cost_barrier: 0, sex: 1, age_group: 11, education: 2, income: 4,
  race_ethnicity: 1,
}

const answered = (v) => v !== undefined && v !== ''

function Field({ f, value, onChange }) {
  const id = `f-${f.name}`
  if (f.kind === 'continuous') {
    return (
      <div className="flex flex-col gap-1.5">
        <label htmlFor={id} className="text-sm font-medium">{f.label}{f.unit ? <span className="text-muted"> ({f.unit})</span> : null}</label>
        <input id={id} className="field" type="number" inputMode="decimal" min={f.min} max={f.max} step={f.step}
          value={value ?? ''} placeholder={`${f.min}–${f.max}`} onChange={(e) => onChange(e.target.value)} />
      </div>
    )
  }
  if (f.options.length <= 3) {  // quick tap buttons for yes/no and short choices
    return (
      <fieldset id={id} className="flex flex-col gap-1.5">
        <legend className="mb-1.5 text-sm font-medium">{f.label}</legend>
        <div className="flex gap-2">
          {f.options.map((o) => {
            const on = String(value) === String(o.value)
            return (
              <button key={o.value} type="button" aria-pressed={on} onClick={() => onChange(String(o.value))}
                className={`seg ${on ? 'border-brand-600 bg-brand-600 text-white' : 'border-[#c7d0da] bg-white text-ink hover:bg-ground'}`}>
                {o.label}
              </button>
            )
          })}
        </div>
      </fieldset>
    )
  }
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">{f.label}</label>
      <select id={id} className="field" value={value ?? ''} onChange={(e) => onChange(e.target.value)}>
        <option value="" disabled>Select…</option>
        {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </div>
  )
}

export default function Assess() {
  const nav = useNavigate()
  const loc = useLocation()
  const from = loc.state?.from
  const [schema, setSchema] = useState(null)
  const [answers, setAnswers] = useState(() => (loc.state?.answers
    ? Object.fromEntries(Object.entries(loc.state.answers).map(([k, v]) => [k, String(v)])) : {}))
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => { api.schema().then(setSchema).catch((e) => setErr(e.message)) }, [])
  const all = useMemo(() => (schema ? schema.groups.flatMap((g) => g.features) : []), [schema])
  const missing = all.filter((f) => !answered(answers[f.name]))
  const done = all.length - missing.length
  const set = (name, v) => { setAnswers((a) => ({ ...a, [name]: v })); setErr('') }

  const submit = async (e) => {
    e.preventDefault()
    if (missing.length) {
      setErr(`Please answer: ${missing.map((f) => f.label).join(', ')}`)
      document.getElementById(`f-${missing[0].name}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      return
    }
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
        actions={<>
          <button type="button" className="btn-secondary" onClick={() => setAnswers(Object.fromEntries(Object.entries(SAMPLE).map(([k, v]) => [k, String(v)])))}>Fill sample patient</button>
          <button type="button" className="btn-secondary" onClick={() => { setAnswers({}); setConsent(false) }}>Clear</button>
        </>}>
        Answer the 22 questions with the patient. Do not enter a name, phone number, Aadhaar or hospital ID.
      </PageHeader>
      {from && (
        <p className="mb-4 rounded-xl border border-brand-100 bg-brand-50 px-4 py-3 text-sm text-brand-700">
          Answers copied from assessment #{from}. Change what you need and run again; #{from} stays unchanged.
        </p>
      )}

      <div className="space-y-4 sm:space-y-5">
        {schema.groups.map((g) => {
          const n = g.features.filter((f) => answered(answers[f.name])).length
          return (
            <section key={g.name} className="card" aria-labelledby={`g-${g.name}`}>
              <div className="mb-4 flex items-center justify-between gap-3">
                <h2 id={`g-${g.name}`} className="text-base font-bold text-brand-700">{g.name}</h2>
                <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${n === g.features.length ? 'bg-[#e8f6ee] text-[#166534]' : 'bg-ground text-muted'}`}>
                  {n === g.features.length && <Check className="size-3.5" aria-hidden="true" />}{n}/{g.features.length}
                </span>
              </div>
              <div className="grid gap-x-5 gap-y-4 sm:grid-cols-2 xl:grid-cols-3">
                {g.features.map((f) => <Field key={f.name} f={f} value={answers[f.name]} onChange={(v) => set(f.name, v)} />)}
              </div>
            </section>
          )
        })}

        <section className="card">
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-brand-600" checked={consent} onChange={(e) => { setConsent(e.target.checked); setErr('') }} />
            <span>The patient gave informed consent for this screening, and the hospital's ethics approval covers its use.</span>
          </label>
        </section>
        <ErrorNote>{err}</ErrorNote>
      </div>

      {/* Action bar: sticky above the tab bar on phones, inline on laptops */}
      <div className="fixed inset-x-0 bottom-[calc(3.5rem+env(safe-area-inset-bottom))] z-20 border-t border-line bg-white/95 px-4 py-3 backdrop-blur lg:static lg:mt-5 lg:rounded-xl lg:border lg:px-5 lg:py-4">
        <div className="mx-auto flex max-w-6xl items-center gap-4">
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold text-muted">{done} of {all.length} answered{consent ? ' · consent ✓' : ''}</p>
            <div className="bar-track mt-1.5"><div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${(done / (all.length || 1)) * 100}%` }} /></div>
          </div>
          <button className="btn-primary shrink-0" disabled={busy}>{busy ? 'Running…' : 'Run prediction'}</button>
        </div>
      </div>
      <div className="h-16 lg:hidden" aria-hidden="true" />
    </form>
  )
}
