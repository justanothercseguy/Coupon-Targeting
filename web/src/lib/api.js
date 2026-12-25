// The scoring API. Set VITE_API_URL at build time for a deployed API;
// an empty value means "same domain as the site".
import { useSyncExternalStore } from 'react'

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

export async function signIn(name, password, create = false) {
  const r = await fetch(`${API}/auth/${create ? 'signup' : 'login'}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, password }) })
  const body = await json(r)
  setAuth({ token: body.token, name: body.name })
}

export async function signOut() {
  await apiFetch('/auth/logout', { method: 'POST' }).catch(() => {})
  setAuth(null)
}
