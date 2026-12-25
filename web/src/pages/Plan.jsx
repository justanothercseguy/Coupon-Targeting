import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Download, Search, Upload } from 'lucide-react'
import { apiFetch, json } from '../lib/api.js'
import { headline, money, setCurrency, toCSV } from '../lib/plan.js'
import { TRUST, useCurrentShop } from '../lib/shops.js'
import { TypeTag } from '../components/types.jsx'

// The main flow for a shop: upload today's customer list, set a budget, and get back
// who to send a discount to, who to skip and why, with the expected cost and profit.

function Card({ title, children, className = '' }) {
  return (
    <section className={`rounded-2xl border border-line bg-panel p-5 ${className}`}>
      {title && <h2 className="mb-3 text-lg font-semibold">{title}</h2>}{children}
    </section>)
}

function NumberField({ label, value, onChange, placeholder, hint }) {
  return (
    <label className="block text-sm"><span className="mb-1 block text-muted">{label}</span>
      <input type="number" value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 tabular-nums outline-none placeholder:text-muted/60 focus:border-accent" />
      {hint && <span className="mt-1 block text-[11px] text-muted/80">{hint}</span>}
    </label>)
}

export function ProfitCurve({ curve, sent }) {
  const rows = curve.sent.map((k, i) => ({ sent: k, profit: curve.profit[i] }))
  return (
    <ResponsiveContainer width="100%" height={240}>
      <LineChart data={rows} margin={{ top: 20, right: 16, bottom: 18, left: 4 }}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="sent" type="number" stroke="var(--text-secondary)" fontSize={12} tickFormatter={(v) => v.toLocaleString('en-US')}
          label={{ value: 'Discounts sent (best customers first)', position: 'insideBottom', offset: -10, fontSize: 12, fill: 'var(--text-secondary)' }} />
        <YAxis stroke="var(--text-secondary)" fontSize={12} width={64} tickFormatter={(v) => Math.round(v).toLocaleString('en-US')} />
        <ReferenceLine y={0} stroke="#474747" />
        {sent > 0 && <ReferenceLine x={sent} stroke="var(--color-accent)" strokeDasharray="3 3"
          label={{ value: 'this plan', position: 'top', fontSize: 11, fill: 'var(--text-secondary)' }} />}
        <Tooltip formatter={(v) => [money(v, true), 'Expected profit']} labelFormatter={(v) => `${v.toLocaleString('en-US')} discounts sent`} />
        <Line dataKey="profit" stroke="var(--series-uplift)" strokeWidth={2} dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>)
}

export function Compare({ plan }) {
  const cols = [['This plan', plan.plan], ['Most likely buyers', plan.most_likely_buyers], ['Everyone', plan.send_everyone]]
  const rows = [['Discounts sent', (t) => t.customers.toLocaleString('en-US')],
    ['Extra orders', (t) => t.extra_purchases.toFixed(1)],
    ['Discounts to people who\'d buy anyway', (t) => t.would_buy_anyway.toLocaleString('en-US')],
    ['Discount cost', (t) => money(t.discount_cost)],
    ['Expected profit', (t) => money(t.expected_profit, true)]]
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm tabular-nums">
        <thead className="text-left text-xs uppercase tracking-wide text-muted">
          <tr className="border-b border-line"><th className="py-2 pr-4 font-medium" />
            {cols.map(([name]) => <th key={name} className="py-2 pr-4 font-medium">{name}</th>)}</tr>
        </thead>
        <tbody>{rows.map(([label, f]) => (
          <tr key={label} className="border-b border-line/60 last:border-0">
            <td className="py-2 pr-4 text-muted">{label}</td>
            {cols.map(([name, t], i) => <td key={name} className={`whitespace-nowrap py-2 pr-4 ${i === 0 ? 'font-semibold' : ''}`}>{f(t)}</td>)}
          </tr>))}</tbody>
      </table>
      <p className="mt-2 text-xs text-muted">"Most likely buyers" is the usual approach: the same number of discounts to the
        customers most likely to buy. Estimates from the model and your settings, not measured results.</p>
    </div>)
}

const PAGE = 50
const HOLD = 'Hold back (comparison)'

// When a list names things differently from the shop's past campaign, let the owner say
// which column is which instead of losing those details.
function ColumnMatch({ modelCols, fileCols, value, onChange, onApply, busy }) {
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Pick the column in your file that holds each detail. Leave "Not in my file" if it isn't there.</p>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {modelCols.map((m) => (
          <label key={m} className="block text-sm"><span className="mb-1 block text-muted">{m}</span>
            <select value={value[m] ?? ''} onChange={(e) => onChange({ ...value, [m]: e.target.value })}
              className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 outline-none focus:border-accent">
              <option value="">Not in my file</option>
              {fileCols.map((c) => <option key={c} value={c}>{c}</option>)}
            </select></label>))}
      </div>
      <button type="button" onClick={onApply} disabled={busy}
        className="rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-accent-ink hover:brightness-110 disabled:opacity-40">
        {busy ? 'Working…' : 'Make the plan with these matches'}</button>
    </div>)
}

function Customers({ rows }) {
  const [tab, setTab] = useState('Send discount')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(0)
  const shown = useMemo(() => rows.filter((r) => (tab === 'all' || r.decision === tab) && r.customer.includes(q.trim())), [rows, tab, q])
  useEffect(() => setPage(0), [tab, q])
  const download = () => {
    const blob = new Blob([toCSV(rows)], { type: 'text/csv' })
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: 'discount_plan.csv' })
    a.click(); URL.revokeObjectURL(a.href)
  }
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {[['Send discount', 'Send'], ...(rows.some((r) => r.decision === HOLD) ? [[HOLD, 'Held back']] : []),
          ['Skip', 'Skip'], ['all', 'Everyone']].map(([k, label]) => (
          <button key={k} type="button" onClick={() => setTab(k)}
            className={`rounded-lg border px-3 py-1.5 text-sm ${tab === k ? 'border-accent bg-accent-soft' : 'border-line text-muted hover:text-ink'}`}>
            {label} ({(k === 'all' ? rows : rows.filter((r) => r.decision === k)).length.toLocaleString('en-US')})</button>))}
        <label className="flex min-w-48 flex-1 items-center gap-2 rounded-lg border border-line bg-panel2 px-3 py-1.5 text-sm">
          <Search size={15} className="text-muted" aria-hidden="true" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a customer" className="w-full bg-transparent outline-none placeholder:text-muted" />
        </label>
        <button type="button" onClick={download} className="flex items-center gap-2 rounded-lg bg-accent px-3 py-1.5 text-sm font-semibold text-accent-ink hover:brightness-110">
          <Download size={15} aria-hidden="true" />Download the plan (CSV)</button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm tabular-nums">
          <thead className="text-left text-xs uppercase tracking-wide text-muted"><tr className="border-b border-line">
            {['Customer', 'Decision', 'Type', 'Chance to buy', 'With discount', 'Expected gain', 'Main reason'].map((h) =>
              <th key={h} className="py-2 pr-4 font-medium">{h}</th>)}</tr></thead>
          <tbody>{shown.slice(page * PAGE, (page + 1) * PAGE).map((r, i) => (
            <tr key={`${r.customer}-${i}`} className="border-b border-line/60 last:border-0">
              <td className="py-2 pr-4">{r.customer}</td>
              <td className="py-2 pr-4">{r.decision === 'Send discount'
                ? <span className="rounded-md bg-accent px-2 py-0.5 text-xs font-medium text-accent-ink">Send</span>
                : r.decision === HOLD ? <span className="rounded-md border border-accent/60 px-2 py-0.5 text-xs text-accent">Hold back</span>
                  : <span className="text-muted">Skip</span>}</td>
              <td className="py-2 pr-4"><TypeTag type={r.type} /></td>
              <td className="py-2 pr-4">{(r.chance_without * 100).toFixed(1)}%</td>
              <td className="py-2 pr-4">{(r.chance_with * 100).toFixed(1)}%</td>
              <td className="py-2 pr-4">{money(r.expected_gain, true)}</td>
              <td className="py-2 text-muted">{r.main_reason}</td>
            </tr>))}</tbody>
        </table>
      </div>
      {shown.length > PAGE && (
        <div className="mt-3 flex items-center gap-3 text-sm text-muted">
          <button type="button" disabled={page === 0} onClick={() => setPage((p) => p - 1)} className="disabled:opacity-30">Previous</button>
          <span>{page * PAGE + 1}–{Math.min((page + 1) * PAGE, shown.length)} of {shown.length.toLocaleString('en-US')}</span>
          <button type="button" disabled={(page + 1) * PAGE >= shown.length} onClick={() => setPage((p) => p + 1)} className="disabled:opacity-30">Next</button>
        </div>)}
    </>)
}

export default function Plan() {
  const { shop, error: listError } = useCurrentShop()
  const [card, setCard] = useState(null)
  const [file, setFile] = useState(null)
  const [budget, setBudget] = useState('')
  const [offer, setOffer] = useState({})
  const [campaign, setCampaign] = useState({})
  const [holdout, setHoldout] = useState('10')
  const [columns, setColumns] = useState({})
  const [busy, setBusy] = useState(false)
  const [plan, setPlan] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!shop) return
    setCard(null); setPlan(null); setFile(null); setError(null)
    apiFetch(`/shops/${shop.id}`).then((r) => r.json()).then((c) => { setCard(c); setOffer({}); setCampaign({}) }).catch(setError)
  }, [shop])

  const useSample = async () => {
    const r = await apiFetch(`/shops/${shop.id}/sample-list`)
    if (!r.ok) { setError(new Error('this shop has no sample list')); return }
    chooseFile(new File([await r.blob()], `${shop.id}_customers.csv`, { type: 'text/csv' }))
  }
  const chooseFile = (f) => { setFile(f); setColumns({}); setPlan(null); setError(null) }
  const run = async (cols = columns) => {
    setBusy(true); setError(null)
    const form = new FormData()
    form.append('file', file)
    const pct = (v) => (v === '' || v == null ? null : Number(v) / 100)
    form.append('config', JSON.stringify({ budget: budget === '' ? null : Number(budget),
      offer: { discount: pct(offer.discount), margin: pct(offer.margin), order_value: offer.order_value || null }, campaign,
      holdout: holdout === '' ? 0 : Number(holdout) / 100, columns: cols }))
    try {
      const body = await json(await apiFetch(`/shops/${shop.id}/plan`, { method: 'POST', body: form }))
      setPlan(body)
      setColumns({ ...body.suggested_matches, ...cols })
    } catch (e) {
      setError(e)
      if (e.detail?.suggested) setColumns({ ...e.detail.suggested, ...cols })
    } finally { setBusy(false) }
  }

  if (listError) return <p className="text-sm">The API isn't reachable ({listError.message}). Start it with <code>python -m uvicorn api.main:app --port 8000</code>.</p>
  if (!card) return <p className="text-muted">Loading shop…</p>
  const s = card.settings
  setCurrency(s.currency)
  const trust = TRUST[card.trust.level]
  const hasOrderValue = card.spec.some((f) => f.name === card.order_value_column)
  // Offer-group details that aren't the discount or margin (e.g. timing) apply to the whole campaign.
  const offerCols = new Set(Object.values(card.offer_columns ?? {}))
  const campaignFields = card.spec.filter((f) => f.group === 'offer' && !offerCols.has(f.name) && f.kind === 'category')

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold">Plan a campaign</h1>
        <p className="mt-1 max-w-3xl text-muted">Upload today's customer list for <b className="text-ink">{card.shop.name}</b>.
          You'll get back who is worth a discount, who would buy anyway, who to leave alone, and what it should cost and earn.</p>
      </div>

      {card.trust.level === 'weak' && (
        <p className="rounded-lg border-l-2 border-[#dc3c3d] bg-[#dc3c3d]/10 px-3 py-2 text-sm">
          <b>Weak evidence:</b> {card.trust.text} The plan below may be little better than choosing at random.</p>)}
      {card.simulated && (
        <p className="rounded-lg border-l-2 border-accent bg-accent-soft/60 px-3 py-2 text-sm">
          <b>Simulated shop:</b> its model learned from simulated customers, so this shows how the tool works, not real results.</p>)}

      <Card title="1. Your customer list">
        <p className="mb-3 text-sm text-muted">A CSV or Excel file with one row per customer and the same details as the shop's past campaign
          (any order; extra columns are ignored, missing ones count as unknown). An ID column is kept so you can match the plan back.</p>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-line px-3 py-2 hover:border-accent">
            <Upload size={15} aria-hidden="true" />{file ? file.name : 'Choose file'}
            <input type="file" accept=".csv,.txt,.xlsx,text/csv" className="hidden" onChange={(e) => e.target.files[0] && chooseFile(e.target.files[0])} />
          </label>
          <button type="button" onClick={useSample} className="text-accent hover:underline">Use a sample list</button>
        </div>
        <details className="mt-3 text-xs text-muted"><summary className="cursor-pointer">Columns this shop's model uses ({card.spec.length})</summary>
          <p className="mt-1">{card.spec.map((f) => f.name).join(', ')}</p></details>
      </Card>

      <Card title="2. Budget and offer">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <NumberField label="Most discounts to send" value={budget} onChange={setBudget} placeholder="no limit"
            hint="Leave blank to send to everyone it pays to send to." />
          <NumberField label="Discount (%)" value={offer.discount ?? ''} placeholder={String(s.discount * 100)}
            onChange={(v) => setOffer((o) => ({ ...o, discount: v }))} />
          <NumberField label="Margin (%)" value={offer.margin ?? ''} placeholder={String(s.margin * 100)}
            onChange={(v) => setOffer((o) => ({ ...o, margin: v }))} />
          {!hasOrderValue && <NumberField label="Average order value" value={offer.order_value ?? ''} placeholder={String(s.order_value)}
            onChange={(v) => setOffer((o) => ({ ...o, order_value: v }))} />}
          <NumberField label="Hold back for comparison (%)" value={holdout} onChange={setHoldout} placeholder="0"
            hint="A random few of the chosen customers get no discount, so you can measure what the discounts really did." />
          {campaignFields.map((f) => (
            <label key={f.name} className="block text-sm"><span className="mb-1 block text-muted">{f.label}</span>
              <select value={campaign[f.name] ?? ''} onChange={(e) => setCampaign((c) => ({ ...c, [f.name]: e.target.value }))}
                className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 outline-none focus:border-accent">
                <option value="">Not sure</option>{f.options.map((o) => <option key={o} value={o}>{o}</option>)}
              </select></label>))}
        </div>
        <button type="button" onClick={() => run()} disabled={!file || busy}
          className="mt-4 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-accent-ink hover:brightness-110 disabled:opacity-40">
          {busy ? 'Working out who to send to…' : 'Make the plan'}</button>
        {error && <p className="mt-3 text-sm text-[#f08a8a]">{error.message}</p>}
      </Card>

      {error?.detail?.model_columns && (
        <Card title="Match your columns">
          <ColumnMatch modelCols={error.detail.model_columns} fileCols={error.detail.file_columns} value={columns}
            onChange={setColumns} onApply={() => run(columns)} busy={busy} />
        </Card>)}

      {plan && (
        <>
          <section className="rounded-2xl bg-accent p-5 text-accent-ink">
            <div className="text-xl font-semibold">{headline(plan)}</div>
            <div className="mt-1 text-sm opacity-80">Estimate from {card.shop.name}'s model{card.simulated ? ' (simulated)' : ''} and
              your settings. Model evidence: {trust.label.toLowerCase()}.</div>
          </section>
          {plan.missing_columns.length > 0 && (
            <p className="rounded-lg border-l-2 border-accent bg-accent-soft/60 px-3 py-2 text-sm">
              Your list has no {plan.missing_columns.join(', ')}. Those were treated as unknown, which makes the plan less sharp.
              {plan.unused_columns.length > 0 && ' If your file calls them something else, match them below.'}</p>)}
          {plan.missing_columns.length > 0 && plan.unused_columns.length > 0 && (
            <details className="rounded-xl border border-line bg-panel p-4" open={Object.keys(plan.suggested_matches ?? {}).length > 0}>
              <summary className="cursor-pointer text-sm font-medium">Match your columns</summary>
              <div className="mt-3"><ColumnMatch modelCols={plan.missing_columns} fileCols={plan.unused_columns} value={columns}
                onChange={setColumns} onApply={() => run(columns)} busy={busy} /></div>
            </details>)}
          <p className="rounded-lg border-l-2 border-accent bg-accent-soft/60 px-3 py-2 text-sm">
            <b>Next:</b> send the discount only to the customers marked <b>Send</b>
            {plan.held_back > 0 && <> and don't contact the {plan.held_back.toLocaleString('en-US')} marked <b>Hold back</b></>}.
            {plan.held_back > 0 ? <> After the campaign, upload who bought on <Link to="/results" className="text-accent hover:underline">Results</Link> to
              see what the discounts really earned.</> : ' With no one held back, the real effect can\'t be measured afterwards.'}</p>
          {plan.warnings?.length > 0 && (
            <div className="rounded-lg border-l-2 border-accent bg-accent-soft/60 px-3 py-2 text-sm">
              <div className="font-medium">What we fixed in your list</div>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">{plan.warnings.map((w) => <li key={w}>{w}</li>)}</ul></div>)}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="Profit as you send more discounts"><ProfitCurve curve={plan.curve} sent={plan.plan.customers} /></Card>
            <Card title="Compared with the usual ways"><Compare plan={plan} /></Card>
          </div>
          <Card title="Who gets a discount"><Customers rows={plan.rows} /></Card>
          <p className="text-sm text-muted">Want to check one person by hand? <Link to="/new-customer" className="text-accent hover:underline">Check one customer</Link>.</p>
        </>)}
    </div>)
}
