import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown, ChevronUp, Mail, Pencil, Store } from 'lucide-react'
import { API } from '../lib/api.js'
import { TRUST, useCurrentShop } from '../lib/shops.js'
import { SegmentTag } from './Dashboard.jsx'

// Score one customer for the selected shop. The form is built from the shop's own
// details (its "spec"), so it works for the built-in shops and for any shop added on
// the Shops page. Only a few essentials are shown; activity signals are filled in from
// the customer's record (a profile) and shown as a short summary; everything is optional:
// a blank detail is "unknown", never a guess.

const isBlank = (v) => v === undefined || v === null || v === ''
const money = (x) => `${x < 0 ? '−' : ''}${Math.abs(x).toFixed(2)}`

function FieldInput({ f, value, onChange }) {
  if (f.kind === 'yesno' || (f.kind === 'category' && f.options.length <= 4)) {
    const opts = f.kind === 'yesno' ? [['yes', 'Yes'], ['no', 'No']] : f.options.map((o) => [o, o])
    const norm = (v) => (v === true ? 'yes' : v === false ? 'no' : String(v).toLowerCase())
    return (
      <div className="flex flex-wrap gap-1">
        {opts.map(([v, text]) => {
          const on = !isBlank(value) && norm(value) === String(v).toLowerCase()
          return (
            <button key={v} type="button" aria-pressed={on} onClick={() => onChange(on ? null : v)}
              className={`rounded-lg border px-3 py-1.5 text-sm ${on ? 'border-accent bg-accent-soft text-ink' : 'border-line text-muted hover:text-ink'}`}>
              {text}</button>)
        })}
      </div>)
  }
  if (f.kind === 'category') {
    return (
      <select value={isBlank(value) ? '' : value} onChange={(e) => onChange(e.target.value || null)}
        className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 text-sm outline-none focus:border-accent">
        <option value="">Unknown</option>
        {f.options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>)
  }
  const step = f.high != null && f.high <= 1 ? 0.05 : 1
  return (
    <input type="number" inputMode="decimal" step={step} value={isBlank(value) ? '' : value} placeholder="unknown"
      onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))}
      className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 text-sm tabular-nums outline-none placeholder:text-muted/60 focus:border-accent" />)
}

function Row({ f, value, onChange }) {
  return (
    <label className="block">
      <span className="mb-1 flex items-baseline justify-between gap-2 text-sm text-muted">
        <span>{f.label}</span>{f.help && <span className="text-[11px] text-muted/70">{f.help}</span>}
      </span>
      <FieldInput f={f} value={value} onChange={onChange} />
    </label>)
}

// One-line summary of a value for the activity chips.
function chip(f, v) {
  if (isBlank(v)) return null
  if (f.kind === 'yesno') return String(v).toLowerCase() === 'yes' || v === true ? f.label : `Not: ${f.label.toLowerCase()}`
  if (f.kind === 'number' && f.high != null && f.high <= 1) return `${f.label}: ${Math.round(v * 100)}%`
  return `${f.label}: ${v}`
}

export default function NewCustomer() {
  const { shop, error: listError } = useCurrentShop()
  const [card, setCard] = useState(null)
  const [values, setValues] = useState({})
  const [offer, setOffer] = useState({})
  const [editActivity, setEditActivity] = useState(false)
  const [showMore, setShowMore] = useState(false)
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)
  const seq = useRef(0)

  // Load the shop's card (fields, settings, profiles) when the shop changes.
  useEffect(() => {
    if (!shop) return
    setCard(null); setRes(null)
    fetch(`${API}/shops/${shop.id}`).then((r) => r.json()).then((c) => {
      setCard(c); setValues({ ...c.profiles?.[0]?.values }); setOffer({})
    }).catch(setErr)
  }, [shop])

  const groups = useMemo(() => {
    const g = { essential: [], activity: [], offer: [], more: [] }
    card?.spec.forEach((f) => g[f.group in g ? f.group : 'more'].push(f))
    return g
  }, [card])
  const offerCols = new Set(Object.values(card?.offer_columns ?? {}))

  // Re-score 250 ms after the last change; ignore answers to older requests.
  useEffect(() => {
    if (!card) return
    const id = ++seq.current
    const timer = setTimeout(async () => {
      try {
        const clean = Object.fromEntries(Object.entries(values).filter(([, v]) => !isBlank(v)))
        const r = await fetch(`${API}/shops/${card.id}/score`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ values: clean, offer }) })
        if (!r.ok) throw new Error(`API answered ${r.status}`)
        const body = await r.json()
        if (id === seq.current) { setRes(body); setErr(null) }
      } catch (e) { if (id === seq.current) setErr(e) }
    }, 250)
    return () => clearTimeout(timer)
  }, [card, values, offer])

  const set = (name) => (v) => setValues((o) => ({ ...o, [name]: v }))
  const loadProfile = (p) => setValues(p ? { ...p.values } : {})

  if (listError) return <ApiDown error={listError} />
  if (!card) return <p className="text-muted">Loading shop…</p>

  const s = card.settings
  const trust = TRUST[card.trust.level]
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold">Score a customer</h1>
          <p className="mt-1 max-w-3xl text-muted">Should this customer get a coupon? The model estimates how much the coupon
            changes their chance of buying, then checks whether that is worth the discount.</p>
        </div>
        <Link to="/shops" className="flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-sm hover:border-accent">
          <Store size={16} aria-hidden="true" />{card.shop.name}
          {card.simulated && <span className="rounded bg-accent-soft px-1.5 text-[11px] font-medium uppercase text-accent">Simulated</span>}
          <span className={`rounded px-1.5 text-[11px] ${trust.cls}`}>{trust.label}</span>
        </Link>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <section className="space-y-6 rounded-2xl border border-line bg-panel p-5 lg:col-span-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm text-muted">Start from:</span>
            {card.profiles.map((p) => (
              <button key={p.name} type="button" onClick={() => loadProfile(p)}
                className="rounded-full border border-line px-3 py-1 text-sm text-muted hover:border-accent hover:text-ink">{p.name}</button>))}
            <button type="button" onClick={() => loadProfile(null)}
              className="rounded-full border border-dashed border-line px-3 py-1 text-sm text-muted hover:text-ink">Unknown customer</button>
          </div>

          <div>
            <h2 className="mb-3 font-semibold">About them</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              {groups.essential.map((f) => <Row key={f.name} f={f} value={values[f.name]} onChange={set(f.name)} />)}
            </div>
          </div>

          {groups.activity.length > 0 && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h2 className="font-semibold">Their activity <span className="text-sm font-normal text-muted">from their record</span></h2>
                <button type="button" onClick={() => setEditActivity((v) => !v)} className="flex items-center gap-1 text-sm text-accent">
                  <Pencil size={14} aria-hidden="true" />{editActivity ? 'Done' : 'Edit'}</button>
              </div>
              {editActivity ? (
                <div className="grid gap-4 sm:grid-cols-2">
                  {groups.activity.map((f) => <Row key={f.name} f={f} value={values[f.name]} onChange={set(f.name)} />)}
                </div>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {groups.activity.map((f) => chip(f, values[f.name])).filter(Boolean).map((t) => (
                    <span key={t} className="rounded-md bg-panel2 px-2 py-1 text-xs">{t}</span>))}
                  {groups.activity.every((f) => isBlank(values[f.name])) &&
                    <span className="text-sm text-muted">No activity on record. That's fine: unknown details are allowed.</span>}
                </div>)}
            </div>)}

          <div>
            <h2 className="mb-3 font-semibold">The offer</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              {groups.offer.map((f) => (
                <Row key={f.name} f={{ ...f, label: offerCols.has(f.name) ? `${f.label} (%)` : f.label }}
                  value={values[f.name] ?? (f.name === card.offer_columns?.discount ? s.discount * 100
                    : f.name === card.offer_columns?.margin ? s.margin * 100 : undefined)}
                  onChange={set(f.name)} />))}
              {!card.offer_columns?.discount && (
                <Row f={{ name: 'discount', kind: 'number', label: 'Discount (%)', high: 100 }}
                  value={offer.discount != null ? offer.discount * 100 : s.discount * 100}
                  onChange={(v) => setOffer((o) => ({ ...o, discount: v == null ? null : v / 100 }))} />)}
              {!card.offer_columns?.margin && (
                <Row f={{ name: 'margin', kind: 'number', label: 'Margin (%)', high: 100 }}
                  value={offer.margin != null ? offer.margin * 100 : s.margin * 100}
                  onChange={(v) => setOffer((o) => ({ ...o, margin: v == null ? null : v / 100 }))} />)}
            </div>
          </div>

          {groups.more.length > 0 && (
            <div>
              <button type="button" onClick={() => setShowMore((v) => !v)} className="flex items-center gap-1 text-sm text-muted hover:text-ink">
                {showMore ? <ChevronUp size={15} /> : <ChevronDown size={15} />}More details (optional, {groups.more.length})</button>
              {showMore && (
                <div className="mt-3 grid gap-4 sm:grid-cols-2">
                  {groups.more.map((f) => <Row key={f.name} f={f} value={values[f.name]} onChange={set(f.name)} />)}
                </div>)}
            </div>)}
        </section>

        <section className="rounded-2xl border border-line bg-panel p-5 lg:col-span-2">
          <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold"><Mail size={18} className="text-accent" aria-hidden="true" />Decision</h2>
          {err && <p className="text-sm">The live model isn't reachable ({err.message}).</p>}
          {!err && !res && <p className="text-sm text-muted">Scoring…</p>}
          {res && <Result res={res} card={card} />}
        </section>
      </div>

      <p className="rounded-xl border border-line bg-panel px-4 py-3 text-xs text-muted">
        {card.shop.description} Model <code className="text-ink">{card.ref}</code>, trained on {card.data.n_rows.toLocaleString('en-US')} customers;
        held-out test: {card.metrics.headline}. {card.trust.text} {card.note}
      </p>
    </div>)
}

function Result({ res, card }) {
  const m = res.money
  return (
    <div className="space-y-4">
      <div className={`rounded-xl p-4 ${res.send_coupon ? 'bg-accent text-accent-ink' : 'bg-panel2'}`}>
        <div className="text-2xl font-semibold">{res.send_coupon ? 'Send the coupon' : "Don't send"}</div>
        <div className={`mt-1 text-sm ${res.send_coupon ? '' : 'text-muted'}`}>
          Expected gain per coupon sent: {money(m.expected_gain)} <span className="opacity-70">(estimate)</span></div>
      </div>
      <div className="grid grid-cols-3 gap-2 text-center">
        {[['Without coupon', `${(res.p_without_coupon * 100).toFixed(1)}%`], ['With coupon', `${(res.p_with_coupon * 100).toFixed(1)}%`],
          ['Uplift', `${res.uplift >= 0 ? '+' : ''}${(res.uplift * 100).toFixed(1)} pts`]].map(([k, v]) => (
          <div key={k} className="rounded-lg bg-panel2/60 p-3"><div className="text-xs text-muted">{k}</div>
            <div className="text-lg font-semibold tabular-nums">{v}</div></div>))}
      </div>
      <div className="flex items-center justify-between text-sm">
        <span>Type: <SegmentTag segment={res.segment} /></span>
        <span className="text-xs text-muted">based on {res.details_given} of {res.details_total} details</span>
      </div>

      {res.drivers.length > 0 && (
        <div>
          <h3 className="mb-1.5 text-sm font-medium">What moved the uplift</h3>
          <ul className="space-y-1 text-sm">
            {res.drivers.map((d) => (
              <li key={d.field} className="flex justify-between gap-2">
                <span className="text-muted">{d.label}: <span className="text-ink">{String(d.value)}</span></span>
                <span className="tabular-nums">{d.effect >= 0 ? '+' : '−'}{Math.abs(d.effect * 100).toFixed(1)} pts</span>
              </li>))}
          </ul>
          <p className="mt-1 text-[11px] text-muted/80">Compared with a typical customer. This explains the model, not proven causes.</p>
        </div>)}

      <div className="rounded-lg bg-panel2/60 p-3 text-xs">
        <div className="mb-1 font-medium">The money (per coupon sent, estimate)</div>
        <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 tabular-nums text-muted">
          <span>Extra purchases × margin</span><span className="text-right text-ink">+{money(m.extra_profit)}</span>
          <span>Discount paid on coupon sales</span><span className="text-right text-ink">−{money(m.coupon_cost)}</span>
          <span>Cost of contacting</span><span className="text-right text-ink">−{money(m.contact_cost)}</span>
        </div>
        <div className="mt-1 text-muted/80">Order value {money(res.order_value)}. {card.simulated ? 'Simulated shop: illustrative only.' : 'From the shop settings.'}</div>
      </div>

      {res.notes.length > 0 && (
        <ul className="list-disc space-y-1 pl-4 text-xs text-muted">{res.notes.map((n) => <li key={n}>{n}</li>)}</ul>)}
    </div>)
}

function ApiDown({ error }) {
  return (
    <div className="space-y-2 rounded-2xl border border-line bg-panel p-5 text-sm">
      <h1 className="text-xl font-semibold">Score a customer</h1>
      <p>The live model isn't reachable ({error.message}).</p>
      <p className="text-muted">Start the API in the project folder: <code className="text-ink">python -m uvicorn api.main:app --port 8000</code></p>
    </div>)
}
