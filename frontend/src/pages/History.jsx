import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, pct } from '../api'
import { useAuth } from '../auth'
import { ChevronRight } from 'lucide-react'
import { BandBadge, ErrorNote, fmtDateTime, PageHeader, Spinner } from '../components/ui'

const DX = { unknown: 'Not yet known', cvd: 'CHD/MI confirmed', no_cvd: 'No CHD' }
const SIZE = 25

export default function History() {
  const { user } = useAuth()
  const [page, setPage] = useState(0)
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { setData(null); api.predictions(SIZE, page * SIZE).then(setData).catch((e) => setErr(e.message)) }, [page])
  if (err) return <ErrorNote>{err}</ErrorNote>
  const pages = data ? Math.max(1, Math.ceil(data.total / SIZE)) : 1
  return (
    <div>
      <PageHeader title="Assessment history">
        {user.role === 'admin' ? 'All anonymised assessments in this hospital.' : 'Your anonymised assessments.'} Open one to add the confirmed diagnosis.
      </PageHeader>
      {data && (
        <ul className="space-y-2.5 sm:hidden">
          {data.items.map((r) => (
            <li key={r.id}>
              <Link to={`/predictions/${r.id}`} className="card flex items-center gap-3 active:bg-ground">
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
          {data.items.length === 0 && <li className="card text-sm text-muted">No assessments yet.</li>}
        </ul>
      )}
      <div className={`card overflow-x-auto p-0 ${data ? 'hidden sm:block' : ''}`}>
        {!data ? <div className="p-5"><Spinner /></div> : (
          <table className="w-full min-w-[720px] text-sm">
            <thead className="text-left text-muted">
              <tr className="border-b border-line">
                {['#', 'Date', 'Risk', 'Band', 'Confidence', 'Doctor', 'Feedback', 'Diagnosis'].map((h) => <th key={h} className="px-4 py-3 font-semibold">{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.items.map((r) => (
                <tr key={r.id} className="border-b border-line last:border-0 hover:bg-ground">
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
              {data.items.length === 0 && <tr><td colSpan={8} className="px-4 py-6 text-muted">No assessments yet.</td></tr>}
            </tbody>
          </table>
        )}
      </div>
      <div className="mt-4 flex items-center justify-between gap-3 text-sm sm:justify-start">
        <button className="btn-secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
        <span className="text-muted">Page {page + 1} of {pages}</span>
        <button className="btn-secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </div>
  )
}
