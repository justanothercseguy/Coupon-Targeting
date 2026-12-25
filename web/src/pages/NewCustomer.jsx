import { useEffect, useRef, useState } from 'react'
import { Mail, RotateCcw, UserPlus } from 'lucide-react'
import { API } from '../lib/api.js'
import { SegmentTag } from './Dashboard.jsx'

// A brand-new customer, described in plain terms, scored live by the second model
// (S-learner trained on the Hillstrom email experiment). Every change re-scores.
const START = { recency: 3, history: 250, mens: false, womens: true, newbie: false, zip_code: 'suburban', channel: 'web' }
const PRESETS = [
  ['Recent web shopper', { recency: 1, history: 180, mens: false, womens: true, newbie: false, zip_code: 'urban', channel: 'web' }],
  ['Lapsed big spender', { recency: 11, history: 1400, mens: true, womens: true, newbie: false, zip_code: 'suburban', channel: 'multichannel' }],
  ['New phone customer', { recency: 4, history: 60, mens: true, womens: false, newbie: true, zip_code: 'rural', channel: 'phone' }],
]
const ADVICE = {
  persuadable: 'The email is likely to change what this customer does.',
  sure_thing: "Likely to visit anyway, so the email adds little.",
  lost_cause: "Unlikely to visit with or without the email.",
  sleeping_dog: "Contact may make this customer less likely to visit.",
}

function Choice({ label, value, options, onChange }) {
  return (
    <fieldset>
      <legend className="mb-1.5 text-sm text-muted">{label}</legend>
      <div className="flex flex-wrap gap-1">
        {options.map(([v, text]) => (
          <button key={String(v)} type="button" onClick={() => onChange(v)} aria-pressed={value === v}
            className={`rounded-lg border px-3 py-1.5 text-sm ${value === v ? 'border-accent bg-accent-soft text-ink' : 'border-line text-muted hover:text-ink'}`}>
            {text}</button>))}
      </div>
    </fieldset>)
}
const YES_NO = [[true, 'Yes'], [false, 'No']]

export default function NewCustomer() {
  const [c, setC] = useState(START)
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)
  const [card, setCard] = useState(null)
  const [log, setLog] = useState([])
  const seq = useRef(0)
  const set = (k) => (v) => setC((o) => ({ ...o, [k]: v }))

  useEffect(() => {
    fetch(`${API}/model/readable`).then((r) => (r.ok ? r.json() : null)).then(setCard).catch(() => {})
  }, [])

  // Re-score 250 ms after the last change; ignore answers to older requests.
  useEffect(() => {
    const id = ++seq.current
    const timer = setTimeout(async () => {
      try {
        const t0 = performance.now()
        const r = await fetch(`${API}/score/readable`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(c) })
        if (!r.ok) throw new Error(r.status === 503 ? 'the readable-details model is not registered in the API' : `API answered ${r.status}`)
        const body = await r.json()
        if (id === seq.current) { setRes({ ...body, ms: performance.now() - t0, input: c }); setErr(null) }
      } catch (e) {
        if (id === seq.current) { setRes(null); setErr(e) }
      }
    }, 250)
    return () => clearTimeout(timer)
  }, [c])

  const save = () => res && setLog((l) => [{ ...res, n: (l[0]?.n ?? 0) + 1 }, ...l].slice(0, 8))
  const rules = card?.decision_rules

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold">Score a new customer</h1>
        <p className="mt-1 max-w-3xl text-muted">
          Describe a customer and the live model decides whether a marketing email is worth sending. It answers with how much the
          email changes their chance of visiting the website, not just how likely they are to visit.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <section className="space-y-5 rounded-2xl border border-line bg-panel p-5 lg:col-span-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm text-muted">Try:</span>
            {PRESETS.map(([name, p]) => (
              <button key={name} type="button" onClick={() => setC(p)}
                className="rounded-full border border-line px-3 py-1 text-sm text-muted hover:border-accent hover:text-ink">{name}</button>))}
            <button type="button" onClick={() => setC(START)} className="ml-auto flex items-center gap-1 text-sm text-muted hover:text-ink">
              <RotateCcw size={14} aria-hidden="true" />Reset</button>
          </div>

          <label className="block">
            <span className="flex justify-between text-sm text-muted"><span>Months since last purchase</span>
              <span className="tabular-nums text-ink">{c.recency}</span></span>
            <input type="range" min={1} max={12} value={c.recency} onChange={(e) => set('recency')(Number(e.target.value))}
              className="mt-2 w-full accent-[var(--color-accent)]" />
          </label>

          <label className="block">
            <span className="block text-sm text-muted">Spent in the past year ($)</span>
            <input type="number" min={0} max={10000} step={10} value={c.history}
              onChange={(e) => set('history')(Math.max(0, Math.min(10000, Number(e.target.value) || 0)))}
              className="mt-1.5 w-40 rounded-lg border border-line bg-panel2 px-3 py-2 tabular-nums outline-none focus:border-accent" />
          </label>

          <div className="grid gap-4 sm:grid-cols-2">
            <Choice label="Bought women's items" value={c.womens} options={YES_NO} onChange={set('womens')} />
            <Choice label="Bought men's items" value={c.mens} options={YES_NO} onChange={set('mens')} />
            <Choice label="New customer (last 12 months)" value={c.newbie} options={YES_NO} onChange={set('newbie')} />
            <Choice label="Area" value={c.zip_code} options={[['urban', 'Urban'], ['suburban', 'Suburban'], ['rural', 'Rural']]} onChange={set('zip_code')} />
            <Choice label="Bought through" value={c.channel} options={[['web', 'Web'], ['phone', 'Phone'], ['multichannel', 'Both']]} onChange={set('channel')} />
          </div>
        </section>

        <section className="rounded-2xl border border-line bg-panel p-5 lg:col-span-2">
          <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold"><Mail size={18} className="text-accent" aria-hidden="true" />Decision</h2>
          {err && (
            <div className="space-y-2 text-sm">
              <p>The live model isn't reachable ({err.message}).</p>
              <p className="text-muted">Start the API in the project folder: <code className="text-ink">python -m uvicorn api.main:app --port 8000</code></p>
            </div>)}
          {!err && !res && <p className="text-sm text-muted">Scoring…</p>}
          {res && (
            <div className="space-y-4">
              <div className={`rounded-xl p-4 ${res.send_coupon ? 'bg-accent text-accent-ink' : 'bg-panel2'}`}>
                <div className="text-2xl font-semibold">{res.send_coupon ? 'Send the email' : "Don't send"}</div>
                <div className={`mt-1 text-sm ${res.send_coupon ? '' : 'text-muted'}`}>{ADVICE[res.segment]}</div>
              </div>
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-lg bg-panel2/60 p-3"><div className="text-xs text-muted">Without email</div>
                  <div className="text-lg font-semibold tabular-nums">{(res.p_without_coupon * 100).toFixed(1)}%</div></div>
                <div className="rounded-lg bg-panel2/60 p-3"><div className="text-xs text-muted">With email</div>
                  <div className="text-lg font-semibold tabular-nums">{(res.p_with_coupon * 100).toFixed(1)}%</div></div>
                <div className="rounded-lg bg-panel2/60 p-3"><div className="text-xs text-muted">Uplift</div>
                  <div className="text-lg font-semibold tabular-nums">{res.uplift >= 0 ? '+' : ''}{(res.uplift * 100).toFixed(1)} pts</div></div>
              </div>
              <p className="text-xs text-muted">Chance of visiting the website within two weeks.</p>
              <div className="flex items-center justify-between gap-2 text-sm">
                <span>Customer type: <SegmentTag segment={res.segment} /></span>
                <span className="text-xs text-muted">{res.ms.toFixed(0)} ms, live</span>
              </div>
              {rules && <p className="text-xs text-muted">
                Rule: send when uplift is at least {(rules.target_threshold * 100).toFixed(1)} pts, the top {(rules.target_share * 100).toFixed(0)}% of
                customers (an illustrative email budget). The type is an estimate; no one is seen both with and without the email.</p>}
              <button type="button" onClick={save}
                className="flex w-full items-center justify-center gap-2 rounded-lg border border-line py-2 text-sm hover:border-accent">
                <UserPlus size={15} aria-hidden="true" />Add to the list below</button>
            </div>)}
        </section>
      </div>

      {log.length > 0 && (
        <section className="rounded-2xl border border-line bg-panel p-5">
          <h2 className="mb-3 text-lg font-semibold">Customers you scored</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-sm tabular-nums">
              <thead className="text-left text-xs uppercase tracking-wide text-muted"><tr className="border-b border-line">
                <th className="py-2 pr-3 font-medium">#</th><th className="py-2 pr-3 font-medium">Last purchase</th>
                <th className="py-2 pr-3 font-medium">Spend</th><th className="py-2 pr-3 font-medium">Area, channel</th>
                <th className="py-2 pr-3 font-medium">Uplift</th><th className="py-2 pr-3 font-medium">Type</th><th className="py-2 font-medium">Decision</th></tr></thead>
              <tbody>{log.map((r) => (
                <tr key={r.n} className="border-b border-line/60 last:border-0">
                  <td className="py-2 pr-3 text-muted">{r.n}</td><td className="py-2 pr-3">{r.input.recency} mo ago</td>
                  <td className="py-2 pr-3">${r.input.history.toLocaleString('en-US')}</td>
                  <td className="py-2 pr-3">{r.input.zip_code}, {r.input.channel}</td>
                  <td className="py-2 pr-3">{(r.uplift * 100).toFixed(1)} pts</td>
                  <td className="py-2 pr-3"><SegmentTag segment={r.segment} /></td>
                  <td className="py-2">{r.send_coupon ? <span className="rounded-md bg-accent px-2 py-0.5 text-xs font-medium text-accent-ink">Send</span> : <span className="text-muted">Don't send</span>}</td>
                </tr>))}</tbody>
            </table>
          </div>
        </section>)}

      <p className="rounded-xl border border-line bg-panel px-4 py-3 text-xs text-muted">
        Model: {card ? <code className="text-ink">{card.ref}</code> : 'S-learner'} trained on the Hillstrom email experiment
        (64,000 customers randomly sent a women's-merchandise email or nothing; outcome = website visit within two weeks)
        {card && `, ${card.metrics.headline} on held-out customers`}. Criteo's model can't take typed-in details because its
        features are anonymised, so this form uses a second model.
      </p>
    </div>)
}
