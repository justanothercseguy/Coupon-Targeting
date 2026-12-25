import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, Store, Upload, XCircle } from 'lucide-react'
import { apiFetch, json } from '../lib/api.js'
import { TRUST, setSelectedShop, useCurrentShop, useShops } from '../lib/shops.js'

// Every shop has its own model, because a coupon works differently in every business.
// Adding a shop = a past campaign (CSV) + a few settings. The data is checked first;
// if it can't support a model, the page says why and suggests a random test instead.

const ICON = { ok: CheckCircle2, warn: AlertTriangle, blocked: XCircle }
const ICON_CLS = { ok: 'text-[#5fd36f]', warn: 'text-accent', blocked: 'text-[#f08a8a]' }

function Checks({ checks }) {
  return (
    <ul className="space-y-2 text-sm">
      {checks.items.map((i) => {
        const I = ICON[i.level]
        return (
          <li key={i.title} className="flex gap-2">
            <I size={17} className={`mt-0.5 shrink-0 ${ICON_CLS[i.level]}`} aria-hidden="true" />
            <div><div className="font-medium">{i.title}</div><div className="text-muted">{i.detail}</div></div>
          </li>)
      })}
    </ul>)
}

// Money settings only enter the profit sums, so they can change any time without retraining.
function EditSettings({ s, onSaved }) {
  const [card, setCard] = useState(null)
  const [values, setValues] = useState(null)
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(false)
  useEffect(() => {
    apiFetch(`/shops/${s.id}`).then(json).then((c) => {
      setCard(c)
      setValues({ ...Object.fromEntries(SETTINGS.filter(([k]) => k !== 'budget_share').map(([k, , scale]) => [k, +(c.settings[k] * scale).toFixed(4)])),
        currency: c.settings.currency ?? '' })
    }).catch(setError)
  }, [s.id])
  const save = async () => {
    setError(null); setSaved(false)
    const body = Object.fromEntries(SETTINGS.filter(([k]) => k !== 'budget_share').map(([k, , scale]) => [k, Number(values[k]) / scale]))
    try {
      await json(await apiFetch(`/shops/${s.id}/settings`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...body, currency: values.currency }) }))
      setSaved(true); onSaved()
    } catch (e) { setError(e) }
  }
  if (!card || !values) return error ? <p className="mt-3 text-sm text-[#f08a8a]">{error.message}</p> : null
  return (
    <div className="mt-3 space-y-3 border-t border-line pt-3">
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="block text-sm"><span className="mb-1 block text-muted">Currency symbol</span>
          <input value={values.currency} maxLength={4} onChange={(e) => setValues((v) => ({ ...v, currency: e.target.value }))}
            className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 outline-none focus:border-accent" /></label>
        {SETTINGS.filter(([k]) => k !== 'budget_share').map(([k, label]) => (
          <label key={k} className="block text-sm"><span className="mb-1 block text-muted">{label}</span>
            <input type="number" value={values[k]} onChange={(e) => setValues((v) => ({ ...v, [k]: e.target.value }))}
              className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 tabular-nums outline-none focus:border-accent" /></label>))}
      </div>
      <div className="flex items-center gap-3 text-sm">
        <button type="button" onClick={save} className="rounded-lg bg-accent px-3 py-1.5 font-semibold text-accent-ink hover:brightness-110">Save settings</button>
        {saved && <span className="text-[#5fd36f]">Saved. New plans use these settings.</span>}
        {error && <span className="text-[#f08a8a]">{error.message}</span>}
      </div>
    </div>)
}

function ShopCard({ s, current, onUse, onChanged }) {
  const t = TRUST[s.trust]
  const [editing, setEditing] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState(null)
  const remove = async () => {
    try { await json(await apiFetch(`/shops/${s.id}`, { method: 'DELETE' })); onChanged() } catch (e) { setError(e) }
  }
  return (
    <div className={`rounded-2xl border bg-panel p-5 ${current ? 'border-accent' : 'border-line'}`}>
      <div className="flex flex-wrap items-center gap-2">
        <Store size={18} className="text-accent" aria-hidden="true" />
        <h3 className="font-semibold">{s.name}</h3>
        {s.simulated && <span className="rounded bg-accent-soft px-1.5 text-[11px] font-medium uppercase text-accent">Simulated</span>}
        {s.builtin && <span className="rounded bg-panel2 px-1.5 text-[11px] uppercase text-muted">Example</span>}
        <span className={`rounded px-1.5 text-[11px] ${t.cls}`}>{t.label}</span>
      </div>
      <p className="mt-2 text-sm text-muted">{s.description}</p>
      <p className="mt-2 text-xs text-muted">{s.n_rows.toLocaleString('en-US')} customers, {s.details} details. Held-out test: {s.headline}</p>
      <button type="button" onClick={onUse} disabled={current}
        className={`mt-3 rounded-lg px-3 py-1.5 text-sm ${current ? 'bg-panel2 text-muted' : 'bg-accent font-medium text-accent-ink hover:brightness-110'}`}>
        {current ? 'Selected' : 'Use this shop'}</button>
      {!s.builtin && (
        <span className="ml-3 inline-flex gap-3 text-sm">
          <button type="button" onClick={() => setEditing(!editing)} className="text-accent hover:underline">{editing ? 'Close settings' : 'Edit settings'}</button>
          {confirming ? (
            <span className="inline-flex gap-2">Delete this shop, its plans and results?
              <button type="button" onClick={remove} className="font-medium text-[#f08a8a] hover:underline">Yes, delete</button>
              <button type="button" onClick={() => setConfirming(false)} className="text-muted hover:underline">Cancel</button></span>
          ) : <button type="button" onClick={() => setConfirming(true)} className="text-muted hover:text-[#f08a8a]">Delete</button>}
        </span>)}
      {error && <p className="mt-2 text-sm text-[#f08a8a]">{error.message}</p>}
      {editing && <EditSettings s={s} onSaved={onChanged} />}
    </div>)
}

const SETTINGS = [
  ['order_value', 'Average order value', 1, 50], ['margin', 'Margin (%)', 100, 30], ['discount', 'Coupon discount (%)', 100, 10],
  ['contact_cost', 'Cost to contact one customer', 1, 0.05], ['budget_share', 'Budget: share of customers (%)', 100, 30],
]

function AddShop({ onDone }) {
  const [name, setName] = useState('')
  const [file, setFile] = useState(null)
  const [info, setInfo] = useState(null)
  const [map, setMap] = useState(null)
  const [settings, setSettings] = useState(Object.fromEntries(SETTINGS.map(([k, , , d]) => [k, d])))
  const [currency, setCurrencySymbol] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  const inspect = async (f) => {
    setFile(f); setInfo(null); setResult(null); setError(null)
    const form = new FormData(); form.append('file', f)
    try {
      const r = await apiFetch(`/shops/inspect`, { method: 'POST', body: form })
      const body = await r.json()
      if (!r.ok) throw new Error(body.detail)
      setInfo(body)
      const s = body.suggested
      setMap({ treatment: s.treatment ?? '', treated_value: '', outcome: s.outcome ?? '', positive_value: '', features: s.features })
    } catch (e) { setError(e) }
  }
  const useExample = async () => {
    const blob = await (await fetch('./sample_campaign.csv')).blob()
    if (!name) setName('Example shop (simulated file)')
    inspect(new File([blob], 'sample_campaign.csv', { type: 'text/csv' }))
  }
  const col = (n) => info.columns.find((c) => c.name === n)
  const isYesNo = (n) => n && col(n)?.examples.every((v) => ['yes', 'no', '1', '0', 'true', 'false', 'y', 'n'].includes(v.toLowerCase()))

  const train = async () => {
    setBusy(true); setResult(null); setError(null)
    const conv = Object.fromEntries(SETTINGS.map(([k, , scale]) => [k, Number(settings[k]) / scale]))
    const mapping = { ...map, treated_value: map.treated_value || null, positive_value: map.positive_value || null }
    const form = new FormData()
    form.append('file', file)
    form.append('config', JSON.stringify({ name, mapping, settings: { ...conv, currency } }))
    try {
      const r = await apiFetch(`/shops`, { method: 'POST', body: form })
      const body = await r.json()
      if (!r.ok) throw new Error(body.detail)
      setResult(body)
      if (body.status === 'trained') onDone(body.id)
    } catch (e) { setError(e) } finally { setBusy(false) }
  }

  const select = (key, label, values) => (
    <label className="block text-sm"><span className="mb-1 block text-muted">{label}</span>
      <select value={map[key]} onChange={(e) => setMap((m) => ({ ...m, [key]: e.target.value,
        features: m.features.filter((f) => f !== e.target.value) }))}
        className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 outline-none focus:border-accent">
        <option value="">Choose…</option>{values.map((v) => <option key={v} value={v}>{v}</option>)}
      </select></label>)
  const valueSelect = (key, column, label) => !column || isYesNo(column) ? null : (
    <label className="block text-sm"><span className="mb-1 block text-muted">{label}</span>
      <select value={map[key]} onChange={(e) => setMap((m) => ({ ...m, [key]: e.target.value }))}
        className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 outline-none focus:border-accent">
        <option value="">Choose…</option>{col(column).examples.map((v) => <option key={v} value={v}>{v}</option>)}
      </select></label>)

  return (
    <section className="space-y-5 rounded-2xl border border-line bg-panel p-5">
      <div>
        <h2 className="text-lg font-semibold">Add a shop</h2>
        <p className="mt-1 text-sm text-muted">Upload a past campaign: one row per customer, with their details, whether they
          got a coupon, and whether they bought. Coupons must have been given out at random (some customers held back),
          otherwise the coupon's effect can't be told apart from who was picked.</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block text-sm"><span className="mb-1 block text-muted">Shop name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. My bakery"
            className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 outline-none focus:border-accent" /></label>
        <div className="text-sm"><span className="mb-1 block text-muted">Past campaign (CSV)</span>
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-line px-3 py-2 hover:border-accent">
              <Upload size={15} aria-hidden="true" />{file ? file.name : 'Choose file'}
              <input type="file" accept=".csv,.txt,.xlsx,text/csv" className="hidden" onChange={(e) => e.target.files[0] && inspect(e.target.files[0])} />
            </label>
            <button type="button" onClick={useExample} className="text-accent hover:underline">Use the example file</button>
            <a href="./sample_campaign.csv" download className="text-muted hover:text-ink">download it</a>
          </div></div>
      </div>

      {info && map && (
        <>
          <p className="text-sm text-muted">{info.rows.toLocaleString('en-US')} rows, {info.columns.length} columns. We guessed the roles below; check them.</p>
          <div className="grid gap-4 sm:grid-cols-2">
            {select('treatment', 'Which column says who got a coupon?', info.columns.map((c) => c.name))}
            {valueSelect('treated_value', map.treatment, 'Which value means "got a coupon"?')}
            {select('outcome', 'Which column says who bought?', info.columns.map((c) => c.name))}
            {valueSelect('positive_value', map.outcome, 'Which value means "bought"?')}
          </div>
          <div>
            <div className="mb-2 text-sm text-muted">Customer details the model may use (untick IDs, names, and anything
              recorded after the coupon was sent)</div>
            <div className="flex flex-wrap gap-1.5">
              {info.columns.filter((c) => c.name !== map.treatment && c.name !== map.outcome).map((c) => {
                const on = map.features.includes(c.name)
                const id = info.suggested.ignore.includes(c.name)
                return (
                  <button key={c.name} type="button" aria-pressed={on} title={`e.g. ${c.examples.join(', ')}`}
                    onClick={() => setMap((m) => ({ ...m, features: on ? m.features.filter((f) => f !== c.name) : [...m.features, c.name] }))}
                    className={`rounded-lg border px-2.5 py-1 text-sm ${on ? 'border-accent bg-accent-soft' : 'border-line text-muted'}`}>
                    {c.name}{id && <span className="ml-1 text-[11px] text-muted">(looks like an ID)</span>}</button>)
              })}
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <label className="block text-sm"><span className="mb-1 block text-muted">Currency symbol</span>
              <input value={currency} maxLength={4} placeholder="e.g. ₹ or $" onChange={(e) => setCurrencySymbol(e.target.value)}
                className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 outline-none focus:border-accent" /></label>
            {SETTINGS.map(([k, label]) => (
              <label key={k} className="block text-sm"><span className="mb-1 block text-muted">{label}</span>
                <input type="number" value={settings[k]} onChange={(e) => setSettings((s) => ({ ...s, [k]: e.target.value }))}
                  className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 tabular-nums outline-none focus:border-accent" /></label>))}
          </div>
          <button type="button" onClick={train} disabled={busy || !name.trim() || !map.treatment || !map.outcome || !map.features.length}
            className="rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-accent-ink hover:brightness-110 disabled:opacity-40">
            {busy ? 'Checking the data and training…' : 'Check data and train'}</button>
        </>)}

      {error && <p className="text-sm text-[#f08a8a]">{error.message}</p>}
      {result && (
        <div className={`space-y-3 rounded-xl border p-4 ${result.status === 'blocked' ? 'border-[#dc3c3d]/50' : 'border-line'}`}>
          <h3 className="font-semibold">{result.status === 'blocked' ? "This data can't support an uplift model yet" : 'Shop added'}</h3>
          <Checks checks={result.checks} />
          {result.status === 'blocked' && (
            <p className="rounded-lg border-l-2 border-accent bg-accent-soft/60 px-3 py-2 text-sm"><b>What to do instead:</b> {result.checks.test_plan.text}</p>)}
          {result.trust && <p className="text-sm">{result.trust.text} <span className="text-muted">({result.metrics.headline})</span></p>}
        </div>)}
    </section>)
}

export default function Shops() {
  const { shops, error, reload } = useShops()
  const { shop } = useCurrentShop()
  const navigate = useNavigate()
  const use = (id) => { setSelectedShop(id); navigate('/') }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold">Shops</h1>
        <p className="mt-1 max-w-3xl text-muted">A coupon works differently in every business, so each shop gets its own
          model, trained on its own past campaign, with its own prices and budget. The shops you add are only visible to you;
          the two example shops are shared by everyone.</p>
      </div>
      {error && <p className="text-sm">The API isn't reachable ({error.message}). Start it with <code>python -m uvicorn api.main:app --port 8000</code>.</p>}
      <div className="grid gap-4 md:grid-cols-2">
        {shops?.map((s) => <ShopCard key={s.id} s={s} current={shop?.id === s.id} onUse={() => use(s.id)} onChanged={reload} />)}
      </div>
      <AddShop onDone={(id) => { reload(); setSelectedShop(id) }} />
    </div>)
}
