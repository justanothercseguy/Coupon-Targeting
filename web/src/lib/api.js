// The scoring API. Set VITE_API_URL at build time for a deployed API;
// an empty value means "same domain as the site".
import { useEffect, useState, useSyncExternalStore } from 'react'

export const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

// Signed-in owner: the API gives a token at sign-in; we keep it in this browser only
// and send it with every request. The server decides what each owner may see.
const KEY = 'uplift.auth'
const listeners = new Set()
const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) } catch { return null } }
let auth = read()
function setAuth(next) {
  auth = next
  if (next) localStorage.setItem(KEY, JSON.stringify(next)); else localStorage.removeItem(KEY)
  listeners.forEach((fn) => fn())
}
export function useAuth() {
  return useSyncExternalStore((fn) => { listeners.add(fn); return () => listeners.delete(fn) }, () => auth)
}

/** fetch() against the API with the owner's token; a 401 signs the browser out. */
export async function apiFetch(path, options = {}) {
  const headers = { ...options.headers, ...(auth ? { Authorization: `Bearer ${auth.token}` } : {}) }
  const r = await fetch(`${API}${path}`, { ...options, headers })
  if (r.status === 401 && auth) setAuth(null)
  return r
}

/** JSON body of a response, throwing the API's message (detail) on an error. */
export async function json(r) {
  const body = await r.json().catch(() => ({}))
  if (!r.ok) {
    const d = body.detail
    const e = new Error(typeof d === 'string' ? d : d?.message ?? `The API answered ${r.status}`)
    e.detail = d
    throw e
  }
  return body
}

/** The server's public settings (notice, invite code needed). On free hosting the server
 * sleeps when idle and takes up to a minute to wake, so keep asking until it answers. */
let siteInfo = null
export function useSite() {
  const [state, setState] = useState(siteInfo ? { site: siteInfo, waiting: false } : { site: null, waiting: false })
  useEffect(() => {
    if (siteInfo) return
    let stop = false, tries = 0
    const ask = () => fetch(`${API}/site`).then((r) => r.json()).then((s) => { siteInfo = s; if (!stop) setState({ site: s, waiting: false }) })
      .catch(() => { tries += 1; if (!stop) { setState({ site: null, waiting: true }); if (tries < 30) setTimeout(ask, 4000) } })
    ask()
    return () => { stop = true }
  }, [])
  return state
}

export async function signIn(name, password, create = false, invite = '') {
  const r = await fetch(`${API}/auth/${create ? 'signup' : 'login'}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, password, invite }) })
  const body = await json(r)
  setAuth({ token: body.token, name: body.name })
}

export async function signOut() {
  await apiFetch('/auth/logout', { method: 'POST' }).catch(() => {})
  setAuth(null)
}
