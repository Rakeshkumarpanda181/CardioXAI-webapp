import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ChevronRight, Search, Trash2, X } from 'lucide-react'
import { api, pct } from '../api'
import { useAuth } from '../auth'
import { BandBadge, ConfirmDialog, ErrorNote, fmtDateTime, PageHeader, Spinner } from '../components/ui'

const DX = { unknown: 'Not yet known', cvd: 'CHD/MI confirmed', no_cvd: 'No CHD' }
const SIZE = 25
const EMPTY = { q: '', band: '', diagnosis: '' }

function Check({ checked, onChange, label }) {
  return (
    <input type="checkbox" className="size-5 shrink-0 cursor-pointer accent-brand-600" checked={checked}
      onChange={onChange} onClick={(e) => e.stopPropagation()} aria-label={label} />
  )
}

export default function History() {
  const { user } = useAuth()
  const loc = useLocation()
  const [page, setPage] = useState(0)
  const [filters, setFilters] = useState({ ...EMPTY, diagnosis: loc.state?.diagnosis || '' })
  const [search, setSearch] = useState('')
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  const [sel, setSel] = useState(new Set())
  const [confirm, setConfirm] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [note, setNote] = useState(loc.state?.deleted ? `Assessment #${loc.state.deleted[0]} deleted.` : '')
  const [reload, setReload] = useState(0)

  useEffect(() => {
    setData(null)
    api.predictions(SIZE, page * SIZE, filters).then(setData).catch((e) => setErr(e.message))
  }, [page, filters, reload])
  useEffect(() => { setSel(new Set()) }, [page, filters])

  const pages = data ? Math.max(1, Math.ceil(data.total / SIZE)) : 1
  const setF = (k, v) => { setPage(0); setFilters((f) => ({ ...f, [k]: v })) }
  const filtered = filters.q || filters.band || filters.diagnosis
  const ids = data?.items.map((r) => r.id) || []
  const allOn = ids.length > 0 && ids.every((i) => sel.has(i))
  const toggle = (id) => setSel((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  const toggleAll = () => setSel(allOn ? new Set() : new Set(ids))

  const remove = async () => {
    setDeleting(true)
    try {
      const r = await api.deletePredictions([...sel])
      setNote(`${r.deleted.length} assessment${r.deleted.length === 1 ? '' : 's'} deleted.`)
      setSel(new Set())
      setConfirm(false)
      if (page > 0 && r.deleted.length === ids.length) setPage(page - 1)
      else setReload((x) => x + 1)
    } catch (e) {
      setErr(e.message)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div>
      <PageHeader title="Assessment history">
        {user.role === 'admin' ? 'All anonymised assessments in this hospital.' : 'Your anonymised assessments.'} Open one to add the confirmed diagnosis.
      </PageHeader>

      {/* Filters */}
      <div className="card mb-4 grid gap-3 sm:grid-cols-[1fr_auto_auto] sm:items-end">
        <form onSubmit={(e) => { e.preventDefault(); setF('q', search.trim()) }} className="relative">
          <label htmlFor="hq" className="sr-only">Find assessment number</label>
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden="true" />
          <input id="hq" className="field pl-9" inputMode="numeric" placeholder="Find assessment #" value={search}
            onChange={(e) => { setSearch(e.target.value); if (!e.target.value) setF('q', '') }} />
        </form>
        <select className="field" aria-label="Risk band" value={filters.band} onChange={(e) => setF('band', e.target.value)}>
          <option value="">All risk bands</option>
          <option value="low">Low risk</option>
          <option value="moderate">Moderate risk</option>
          <option value="high">High risk</option>
        </select>
        <select className="field" aria-label="Diagnosis" value={filters.diagnosis} onChange={(e) => setF('diagnosis', e.target.value)}>
          <option value="">Any diagnosis</option>
          <option value="unknown">Waiting for diagnosis</option>
          <option value="cvd">CHD/MI confirmed</option>
          <option value="no_cvd">No CHD</option>
        </select>
        {filtered && (
          <button type="button" className="inline-flex items-center gap-1 justify-self-start text-sm font-semibold text-brand-600 hover:underline sm:col-span-3"
            onClick={() => { setSearch(''); setPage(0); setFilters(EMPTY) }}>
            <X className="size-4" aria-hidden="true" /> Clear filters
          </button>
        )}
      </div>

      {note && <p className="mb-3 rounded-xl bg-[#e8f6ee] px-4 py-2.5 text-sm font-semibold text-[#166534]" role="status">{note}</p>}
      <ErrorNote>{err}</ErrorNote>

      {/* Selection bar */}
      {data && data.items.length > 0 && (
        <div className="mb-3 flex min-h-11 items-center gap-3">
          <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
            <Check checked={allOn} onChange={toggleAll} label="Select all on this page" /> Select all
          </label>
          <span className="text-sm text-muted">{data.total} assessment{data.total === 1 ? '' : 's'}{filtered ? ' match' : ''}</span>
          {sel.size > 0 && (
            <button className="ml-auto inline-flex min-h-10 items-center gap-2 rounded-lg bg-high px-3 text-sm font-semibold text-white hover:opacity-90"
              onClick={() => setConfirm(true)}>
              <Trash2 className="size-4" aria-hidden="true" /> Delete {sel.size}
            </button>
          )}
        </div>
      )}

      {/* Phone: cards */}
      {data && (
        <ul className="space-y-2.5 sm:hidden">
          {data.items.map((r) => (
            <li key={r.id} className={`card flex items-center gap-3 ${sel.has(r.id) ? 'ring-2 ring-brand-600' : ''}`}>
              <Check checked={sel.has(r.id)} onChange={() => toggle(r.id)} label={`Select assessment ${r.id}`} />
              <Link to={`/predictions/${r.id}`} className="flex min-w-0 flex-1 items-center gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2"><span className="font-semibold">#{r.id}</span><BandBadge band={r.band} /></div>
                  <p className="mt-1 text-xs text-muted">{fmtDateTime(r.created_at)} · {r.doctor_name}</p>
                  <p className="mt-0.5 text-xs text-muted">{DX[r.diagnosis]}{r.has_feedback ? ' · feedback given' : ''}</p>
                </div>
                <div className="text-right">
                  <p className="text-lg font-bold tabular-nums">{pct(r.risk)}</p>
                  <p className="text-xs capitalize text-muted">{r.confidence}</p>
                </div>
                <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden="true" />
              </Link>
            </li>
          ))}
          {data.items.length === 0 && <li className="card text-sm text-muted">{filtered ? 'No assessments match these filters.' : 'No assessments yet.'}</li>}
        </ul>
      )}

      {/* Tablet / laptop: table */}
      <div className={`card overflow-x-auto p-0 ${data ? 'hidden sm:block' : ''}`}>
        {!data ? <div className="p-5"><Spinner /></div> : (
          <table className="w-full min-w-[760px] text-sm">
            <thead className="text-left text-muted">
              <tr className="border-b border-line">
                <th className="w-10 px-4 py-3"><span className="sr-only">Select</span></th>
                {['#', 'Date', 'Risk', 'Band', 'Confidence', 'Doctor', 'Feedback', 'Diagnosis'].map((h) => <th key={h} className="px-4 py-3 font-semibold">{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.items.map((r) => (
                <tr key={r.id} className={`border-b border-line last:border-0 hover:bg-ground ${sel.has(r.id) ? 'bg-brand-50' : ''}`}>
                  <td className="px-4 py-3"><Check checked={sel.has(r.id)} onChange={() => toggle(r.id)} label={`Select assessment ${r.id}`} /></td>
                  <td className="px-4 py-3"><Link className="font-semibold text-brand-600 hover:underline" to={`/predictions/${r.id}`}>#{r.id}</Link></td>
                  <td className="whitespace-nowrap px-4 py-3">{fmtDateTime(r.created_at)}</td>
                  <td className="px-4 py-3 font-semibold tabular-nums">{pct(r.risk)}</td>
                  <td className="px-4 py-3"><BandBadge band={r.band} /></td>
                  <td className="px-4 py-3 capitalize">{r.confidence}</td>
                  <td className="px-4 py-3">{r.doctor_name}</td>
                  <td className="px-4 py-3">{r.has_feedback ? 'Given' : '—'}</td>
                  <td className="px-4 py-3">{DX[r.diagnosis]}</td>
                </tr>
              ))}
              {data.items.length === 0 && <tr><td colSpan={9} className="px-4 py-6 text-muted">{filtered ? 'No assessments match these filters.' : 'No assessments yet.'}</td></tr>}
            </tbody>
          </table>
        )}
      </div>

      <div className="mt-4 flex items-center justify-between gap-3 text-sm sm:justify-start">
        <button className="btn-secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
        <span className="text-muted">Page {page + 1} of {pages}</span>
        <button className="btn-secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</button>
      </div>

      <ConfirmDialog open={confirm} busy={deleting} onConfirm={remove} onCancel={() => setConfirm(false)}
        title={`Delete ${sel.size} assessment${sel.size === 1 ? '' : 's'}?`} confirmLabel={`Delete ${sel.size}`}>
        Selected: {[...sel].sort((a, b) => a - b).map((i) => `#${i}`).join(', ')}. Their results, explanations and feedback
        are removed permanently. This cannot be undone, and they will no longer count in the hospital validation study.
      </ConfirmDialog>
    </div>
  )
}
