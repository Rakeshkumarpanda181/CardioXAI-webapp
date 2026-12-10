// Small fetch wrapper. The token lives in sessionStorage (cleared when the tab closes).
const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
const KEY = 'cardioxai.token'

export const token = {
  get: () => { try { return sessionStorage.getItem(KEY) } catch { return null } },
  set: (t) => { try { sessionStorage.setItem(KEY, t) } catch { /* private mode */ } },
  clear: () => { try { sessionStorage.removeItem(KEY) } catch { /* ignore */ } },
}

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status }
}

async function request(path, { method = 'GET', body, form, raw } = {}) {
  const headers = {}
  const t = token.get()
  if (t) headers.Authorization = `Bearer ${t}`
  let payload
  if (form) {
    payload = new URLSearchParams(form)
    headers['Content-Type'] = 'application/x-www-form-urlencoded'
  } else if (body !== undefined) {
    payload = JSON.stringify(body)
    headers['Content-Type'] = 'application/json'
  }
  const res = await fetch(`${BASE}${path}`, { method, headers, body: payload })
  if (res.status === 401 && !path.startsWith('/api/auth/login')) {
    token.clear()
    window.dispatchEvent(new Event('cardioxai:logout'))
  }
  if (!res.ok) {
    let msg = res.statusText
    try {
      const j = await res.json()
      msg = typeof j.detail === 'string' ? j.detail : (j.detail || []).map((d) => d.msg).join('; ') || msg
    } catch { /* not JSON */ }
    throw new ApiError(res.status, msg)
  }
  if (raw) return res
  return res.status === 204 ? null : res.json()
}

export const api = {
  login: (email, password) => request('/api/auth/login', { method: 'POST', form: { username: email, password } }),
  me: () => request('/api/auth/me'),
  forgot: (email) => request('/api/auth/forgot', { method: 'POST', body: { email } }),
  changePassword: (current_password, new_password) => request('/api/auth/change-password', { method: 'POST', body: { current_password, new_password } }),
  resetRequests: () => request('/api/admin/reset-requests'),
  setTempPassword: (id, password) => request(`/api/admin/reset-requests/${id}/temp-password`, { method: 'POST', body: { password } }),
  dismissReset: (id) => request(`/api/admin/reset-requests/${id}/dismiss`, { method: 'POST' }),
  health: () => request('/api/health'),
  schema: () => request('/api/model/schema'),
  info: () => request('/api/model/info'),
  predict: (answers) => request('/api/predictions', { method: 'POST', body: { answers, consent: true } }),
  prediction: (id) => request(`/api/predictions/${id}`),
  retry: (id) => request(`/api/predictions/${id}/explain`, { method: 'POST' }),
  predictions: (limit = 25, offset = 0, filters = {}) => {
    const qs = new URLSearchParams({ limit, offset })
    Object.entries(filters).forEach(([k, v]) => { if (v) qs.set(k, v) })
    return request(`/api/predictions?${qs}`)
  },
  deletePrediction: (id) => request(`/api/predictions/${id}`, { method: 'DELETE' }),
  deletePredictions: (ids) => request('/api/predictions/delete', { method: 'POST', body: { ids } }),
  patientText: (id, lang) => request(`/api/predictions/${id}/patient-text?lang=${lang}`),
  feedback: (id, body) => request(`/api/predictions/${id}/feedback`, { method: 'PUT', body }),
  report: (id) => request(`/api/predictions/${id}/report.pdf`, { raw: true }),
  stats: () => request('/api/admin/stats'),
  doctors: () => request('/api/admin/doctors'),
  addDoctor: (body) => request('/api/admin/doctors', { method: 'POST', body }),
  updateDoctor: (id, body) => request(`/api/admin/doctors/${id}`, { method: 'PATCH', body }),
  audit: (limit = 100) => request(`/api/admin/audit?limit=${limit}`),
  exportCsv: () => request('/api/admin/export.csv', { raw: true }),
}

export async function download(resPromise, filename) {
  const res = await resPromise
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

export const pct = (p, d = 1) => `${(p * 100).toFixed(d)}%`
