// Thin API client. Zero-login: an anonymous session id lives in localStorage
// and is sent on every request as X-Session-Id.

const SESSION_KEY = 'dc_session_id'

function randomId() {
  if (globalThis.crypto?.randomUUID) return crypto.randomUUID().replace(/-/g, '')
  // fallback for non-secure contexts (e.g. http://192.168.x.x)
  return Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join('')
}

export function getSessionId() {
  let id = localStorage.getItem(SESSION_KEY)
  if (!id || !/^[A-Za-z0-9]{8,48}$/.test(id)) {
    id = randomId()
    localStorage.setItem(SESSION_KEY, id)
  }
  return id
}

export function rotateSessionId() {
  const id = randomId()
  localStorage.setItem(SESSION_KEY, id)
  return id
}

async function request(path, { method = 'GET', json, form, signal } = {}) {
  const headers = { 'X-Session-Id': getSessionId() }
  let body
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(json)
  } else if (form) {
    body = form
  }
  const res = await fetch(path, { method, headers, body, signal })
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const data = await res.json()
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } catch { /* not json */ }
    throw new Error(detail)
  }
  return res.json()
}

const fileForm = (file) => {
  const f = new FormData()
  f.append('file', file)
  return f
}

export const api = {
  ingestPdf: (file) => request('/api/ingest/pdf', { method: 'POST', form: fileForm(file) }),
  ingestUrl: (url) => request('/api/ingest/url', { method: 'POST', json: { url } }),
  ingestText: (text, title) => request('/api/ingest/text', { method: 'POST', json: { text, title } }),
  uploadImage: (file) => request('/api/upload/image', { method: 'POST', form: fileForm(file) }),
  listSources: () => request('/api/sources'),
  deleteSource: (id) => request(`/api/sources/${id}`, { method: 'DELETE' }),
  clearSession: () => request('/api/session', { method: 'DELETE' }),
}

export const fileUrl = (relPath) => (relPath ? `/api/files/${relPath}` : '')

/** POST /api/chat and parse the Server-Sent-Events stream. */
export async function streamChat(payload, onEvent, signal) {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Session-Id': getSessionId() },
    body: JSON.stringify(payload),
    signal,
  })
  if (!res.ok || !res.body) {
    let msg = `${res.status} ${res.statusText}`
    try { msg = (await res.json()).detail || msg } catch { /* ignore */ }
    throw new Error(msg)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let idx
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      const frame = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      for (const line of frame.split('\n')) {
        if (line.startsWith('data:')) {
          try { onEvent(JSON.parse(line.slice(5).trim())) } catch { /* partial */ }
        }
      }
    }
  }
}

export const isUrl = (s) => /^https?:\/\/\S+$/i.test(s.trim())
