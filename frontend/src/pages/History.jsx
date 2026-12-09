import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, pct } from '../api'
import { useAuth } from '../auth'
import { BandBadge, ErrorNote, PageHeader, Spinner } from '../components/ui'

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
      <div className="card overflow-x-auto p-0">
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
                  <td className="px-4 py-3">{new Date(r.created_at).toLocaleString()}</td>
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
      <div className="mt-4 flex items-center gap-3 text-sm">
        <button className="btn-secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
        <span className="text-muted">Page {page + 1} of {pages}</span>
        <button className="btn-secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </div>
  )
}
