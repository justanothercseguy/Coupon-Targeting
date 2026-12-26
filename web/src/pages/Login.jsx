import { useState } from 'react'
import { Ticket } from 'lucide-react'
import { signIn, useSite } from '../lib/api.js'

// Each shop owner has an account, so one shop's customers are never shown to another.
export default function Login() {
  const [create, setCreate] = useState(false)
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [invite, setInvite] = useState('')
  const { site, waiting } = useSite()
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(null)
    try { await signIn(name, password, create, invite) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const field = 'w-full rounded-lg border border-line bg-panel2 px-3 py-2 outline-none focus:border-accent'
  return (
    <div className="flex min-h-screen items-center justify-center px-5">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl border border-line bg-panel p-6">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-accent-ink"><Ticket size={18} aria-hidden="true" /></span>
          <div className="font-semibold">Coupon Uplift</div>
        </div>
        <div>
          <h1 className="text-xl font-semibold">{create ? 'Create your account' : 'Sign in'}</h1>
          <p className="mt-1 text-sm text-muted">Your shops, customer lists and results are only visible to you.</p>
        </div>
        <label className="block text-sm"><span className="mb-1 block text-muted">User name</span>
          <input className={field} value={name} autoComplete="username" onChange={(e) => setName(e.target.value)} /></label>
        <label className="block text-sm"><span className="mb-1 block text-muted">Password{create && ' (at least 8 characters)'}</span>
          <input className={field} type="password" value={password} autoComplete={create ? 'new-password' : 'current-password'}
            onChange={(e) => setPassword(e.target.value)} /></label>
        {create && site?.invite_required && (
          <label className="block text-sm"><span className="mb-1 block text-muted">Invite code</span>
            <input className={field} value={invite} onChange={(e) => setInvite(e.target.value)} /></label>)}
        {waiting && <p className="text-sm text-muted">Waking the server up. On free hosting it sleeps when nobody uses it, so this can take up to a minute…</p>}
        {site?.notice && <p className="rounded-lg border-l-2 border-accent bg-accent-soft/60 px-3 py-2 text-sm">{site.notice}</p>}
        {error && <p className="text-sm text-[#f08a8a]">{error === 'Failed to fetch' ? "Can't reach the server yet; try again in a moment." : error}</p>}
        <button type="submit" disabled={busy || !name || !password || !site}
          className="w-full rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-accent-ink hover:brightness-110 disabled:opacity-40">
          {busy ? 'One moment…' : !site ? 'Connecting…' : create ? 'Create account' : 'Sign in'}</button>
        <button type="button" onClick={() => { setCreate(!create); setError(null) }} className="w-full text-sm text-accent hover:underline">
          {create ? 'I already have an account' : 'New here? Create an account'}</button>
      </form>
    </div>)
}
