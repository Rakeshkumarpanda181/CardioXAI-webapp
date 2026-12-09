import { useEffect, useState } from 'react'
import { api } from '../api'
import { ErrorNote } from './ui'

function Scale({ label, value, onChange, low, high }) {
  return (
    <fieldset>
      <legend className="text-sm font-medium">{label}</legend>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <span className="text-xs text-muted">{low}</span>
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" aria-pressed={value === n} aria-label={`${label}: ${n} of 5`}
            onClick={() => onChange(n)}
            className={`size-11 rounded-lg border text-sm font-semibold ${value === n ? 'border-brand-600 bg-brand-600 text-white' : 'border-[#c7d0da] bg-white hover:bg-ground'}`}>{n}</button>
        ))}
        <span className="text-xs text-muted">{high}</span>
      </div>
    </fieldset>
  )
}

export default function FeedbackForm({ p, onSaved }) {
  const init = p.feedback || {}
  const [f, setF] = useState({ trust: init.trust ?? null, usefulness: init.usefulness ?? null,
    factors_agree: init.factors_agree ?? null, diagnosis: init.diagnosis ?? 'unknown', comment: init.comment ?? '' })
  const [state, setState] = useState('')
  useEffect(() => { if (p.feedback) setState('saved') }, [p.feedback])
  const set = (k, v) => { setF((x) => ({ ...x, [k]: v })); setState('') }
  const save = async (e) => {
    e.preventDefault()
    setState('saving')
    try { await api.feedback(p.id, f); setState('saved'); onSaved?.() } catch (e2) { setState(e2.message) }
  }
  return (
    <form onSubmit={save} className="card space-y-5" aria-labelledby="fb-h">
      <div>
        <h2 id="fb-h" className="text-base font-bold">Doctor feedback</h2>
        <p className="mt-1 text-sm text-muted">Your answers are the main evidence for the validation study. Add the confirmed diagnosis once tests are back.</p>
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <Scale label="How much do you trust this prediction?" value={f.trust} onChange={(v) => set('trust', v)} low="not at all" high="fully" />
        <Scale label="How useful were the explanations?" value={f.usefulness} onChange={(v) => set('usefulness', v)} low="not useful" high="very useful" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="text-sm font-medium">Do the top factors match your clinical judgement?
          <select className="field mt-1.5" value={f.factors_agree ?? ''} onChange={(e) => set('factors_agree', e.target.value || null)}>
            <option value="">Not answered</option><option value="yes">Yes</option><option value="partly">Partly</option><option value="no">No</option>
          </select>
        </label>
        <label className="text-sm font-medium">Confirmed diagnosis (after clinical tests)
          <select className="field mt-1.5" value={f.diagnosis} onChange={(e) => set('diagnosis', e.target.value)}>
            <option value="unknown">Not yet known</option>
            <option value="cvd">Coronary heart disease / MI confirmed</option>
            <option value="no_cvd">No coronary heart disease</option>
          </select>
        </label>
      </div>
      <label className="block text-sm font-medium">Comment
        <textarea className="field mt-1.5" rows={3} maxLength={2000} value={f.comment} onChange={(e) => set('comment', e.target.value)}
          placeholder="For example: the counterfactual matched the advice I gave" />
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn-primary" disabled={state === 'saving'}>{state === 'saving' ? 'Saving…' : 'Save feedback'}</button>
        {state === 'saved' && <span className="text-sm font-semibold text-[#166534]">Saved</span>}
        {state && !['saved', 'saving'].includes(state) && <ErrorNote>{state}</ErrorNote>}
      </div>
    </form>
  )
}
