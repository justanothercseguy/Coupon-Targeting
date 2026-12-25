import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download, Upload } from 'lucide-react'
import { apiFetch, json } from '../lib/api.js'
import { money, setCurrency } from '../lib/plan.js'
import { useCurrentShop } from '../lib/shops.js'

// After a campaign: upload who bought, compare the customers who got the discount with the
// random few held back, and see what the discounts really earned (with a 95% interval).

const pct = (x) => `${(x * 100).toFixed(1)}%`
const pts = (x) => `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(1)} pts`
const range = ([lo, hi], f) => `${f(lo)} to ${f(hi)}`

const VERDICT = {
  worked: ['The discounts made money', 'Even the low end of the 95% range is a profit.', 'border-[#0aac23]/60 bg-[#0aac23]/10'],
  lost_money: ['The discounts lost money', 'Even the high end of the 95% range is a loss.', 'border-[#dc3c3d]/60 bg-[#dc3c3d]/10'],
  not_clear_yet: ['Not clear yet', 'The 95% range includes both a profit and a loss, often because too few customers were in the campaign. '
    + 'Run it on more customers, or hold back more of them next time.', 'border-accent/60 bg-accent-soft/60'],
}

function Card({ title, children }) {
  return <section className="rounded-2xl border border-line bg-panel p-5"><h2 className="mb-3 font-semibold">{title}</h2>{children}</section>
}

function Measured({ r }) {
  if (r.status === 'no_comparison') return (
    <p className="text-sm">Matched {r.matched.toLocaleString('en-US')} customers, but {r.groups.held_back.customers ? 'none got a discount' : 'nobody was held back'},
      so there's nothing to compare. Next time keep "Hold back for comparison" above 0%.</p>)
  const [title, text, cls] = VERDICT[r.status]
  const g = r.groups
  return (
    <div className="space-y-4">
      <div className={`rounded-xl border p-4 ${cls}`}>
        <div className="text-lg font-semibold">{title}: {money(r.profit, true)}</div>
        <div className="text-sm">95% range {range(r.profit_ci, (x) => money(x, true))}. {text}</div>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        {[['Bought, with discount', pct(g.sent.rate), `${g.sent.bought.toLocaleString('en-US')} of ${g.sent.customers.toLocaleString('en-US')}`],
          ['Bought, held back', pct(g.held_back.rate), `${g.held_back.bought.toLocaleString('en-US')} of ${g.held_back.customers.toLocaleString('en-US')}`],
          ['Extra orders from the discount', r.extra_orders.toFixed(0), `95% range ${range(r.extra_orders_ci, (x) => x.toFixed(0))}`]].map(([k, v, sub]) => (
          <div key={k} className="rounded-xl border border-line p-4">
            <div className="text-2xl font-semibold tabular-nums">{v}</div><div className="text-sm">{k}</div><div className="text-xs text-muted">{sub}</div>
          </div>))}
      </div>
      <table className="w-full text-sm tabular-nums"><tbody>
        {[['Measured uplift', `${pts(r.uplift)} (95% range ${range(r.uplift_ci, pts)})`],
          ['The plan expected', r.predicted_uplift == null ? '–' : `${pts(r.predicted_uplift)} uplift, ${money(r.plan_expected_profit, true)} profit`],
          ['Customers matched', `${r.matched.toLocaleString('en-US')} of ${r.planned.toLocaleString('en-US')} in the plan`
            + (r.lists_buyers_only ? ' (your file lists buyers only, so everyone else counts as not bought)' : '')]].map(([k, v]) => (
          <tr key={k} className="border-b border-line/60 last:border-0"><td className="py-2 pr-4 text-muted">{k}</td><td className="py-2">{v}</td></tr>))}
      </tbody></table>
      <p className="text-xs text-muted">Measured from your own campaign: the held-back customers were picked at random from the same people,
        so the difference in buying is down to the discount. Profit uses your order value, margin and discount settings.</p>
    </div>)
}

function Upload_({ shopId, planId, onDone }) {
  const [file, setFile] = useState(null)
  const [cols, setCols] = useState(null)
  const [pick, setPick] = useState({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const send = async (f = file, config = {}) => {
    setBusy(true); setError(null)
    const form = new FormData()
    form.append('file', f)
    form.append('config', JSON.stringify(config))
    try {
      onDone(await json(await apiFetch(`/shops/${shopId}/plans/${planId}/results`, { method: 'POST', body: form })))
    } catch (e) {
      setError(e)
      if (e.detail?.file_columns) { setCols(e.detail.file_columns); setPick({ id_column: e.detail.guess?.id_column ?? '', outcome_column: e.detail.guess?.outcome_column ?? '' }) }
    } finally { setBusy(false) }
  }
  return (
    <div className="space-y-3 text-sm">
      <p className="text-muted">A CSV or Excel file from your shop or email tool with a customer ID column and a column saying whether
        they bought (yes/no or 1/0). A list of buyers only also works.</p>
      <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-line px-3 py-2 hover:border-accent">
        <Upload size={15} aria-hidden="true" />{file ? file.name : 'Choose the file'}
        <input type="file" accept=".csv,.txt,.xlsx,text/csv" className="hidden"
          onChange={(e) => { const f = e.target.files[0]; if (f) { setFile(f); setCols(null); send(f) } }} />
      </label>
      {cols && (
        <div className="grid gap-3 sm:grid-cols-3">
          {[['id_column', 'Customer column'], ['outcome_column', 'Bought column']].map(([k, label]) => (
            <label key={k} className="block"><span className="mb-1 block text-muted">{label}</span>
              <select value={pick[k] ?? ''} onChange={(e) => setPick((p) => ({ ...p, [k]: e.target.value }))}
                className="w-full rounded-lg border border-line bg-panel2 px-3 py-2 outline-none focus:border-accent">
                <option value="">Pick one</option>{cols.map((c) => <option key={c} value={c}>{c}</option>)}</select></label>))}
          <button type="button" disabled={busy || !pick.id_column || !pick.outcome_column} onClick={() => send(file, pick)}
            className="self-end rounded-lg bg-accent px-4 py-2 font-semibold text-accent-ink hover:brightness-110 disabled:opacity-40">Measure</button>
        </div>)}
      {busy && <p className="text-muted">Measuring…</p>}
      {error && <p className="text-[#f08a8a]">{error.message}</p>}
    </div>)
}

export default function Results() {
  const { shop, error: listError } = useCurrentShop()
  const [plans, setPlans] = useState(null)
  const [picked, setPicked] = useState(null)
  const [error, setError] = useState(null)
  const load = (keep) => apiFetch(`/shops/${shop.id}/plans`).then(json).then((ps) => {
    setPlans(ps); setPicked(keep ?? ps[0]?.plan_id ?? null)
  }).catch(setError)
  useEffect(() => { if (shop) { setPlans(null); setPicked(null); load() } }, [shop]) // eslint-disable-line react-hooks/exhaustive-deps

  if (listError || error) return <p className="text-sm text-[#f08a8a]">{(listError || error).message}</p>
  if (!plans) return <p className="text-muted">Loading…</p>
  const p = plans.find((x) => x.plan_id === picked)
  setCurrency(p?.currency)
  const download = async () => {
    const r = await apiFetch(`/shops/${shop.id}/plans/${p.plan_id}/list`)
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(await r.blob()), download: `plan_${p.plan_id}.csv` })
    a.click(); URL.revokeObjectURL(a.href)
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold">Results</h1>
        <p className="mt-1 max-w-3xl text-muted">After a campaign, upload who bought. We compare the customers who got the discount with
          the random few held back, and show what the discounts really earned for <b className="text-ink">{shop.name}</b>.</p>
      </div>
      {!plans.length ? (
        <Card title="No plans yet">
          <p className="text-sm text-muted">Make a plan on <Link to="/plan" className="text-accent hover:underline">Plan a campaign</Link>, send
            the discounts, then come back here with who bought.</p>
        </Card>
      ) : (
        <>
          <Card title="Your plans">
            <div className="overflow-x-auto"><table className="w-full text-sm tabular-nums">
              <thead className="text-left text-xs uppercase tracking-wide text-muted"><tr className="border-b border-line">
                {['', 'Made', 'File', 'Sent', 'Held back', 'Expected profit', 'Measured profit'].map((h) => <th key={h} className="py-2 pr-4 font-medium">{h}</th>)}</tr></thead>
              <tbody>{plans.map((x) => { setCurrency(x.currency); return (
                <tr key={x.plan_id} className="border-b border-line/60 last:border-0">
                  <td className="py-2 pr-4"><input type="radio" name="plan" checked={x.plan_id === picked} onChange={() => setPicked(x.plan_id)}
                    aria-label={`Plan from ${x.created_at}`} className="accent-[#f5b800]" /></td>
                  <td className="py-2 pr-4">{new Date(x.created_at).toLocaleString()}</td>
                  <td className="py-2 pr-4 text-muted">{x.file}</td>
                  <td className="py-2 pr-4">{x.sent.toLocaleString('en-US')}</td>
                  <td className="py-2 pr-4">{x.held_back.toLocaleString('en-US')}</td>
                  <td className="py-2 pr-4">{money(x.expected_profit, true)}</td>
                  <td className="py-2 pr-4">{x.results?.profit != null ? money(x.results.profit, true) : <span className="text-muted">not yet</span>}</td>
                </tr>) })}</tbody>
            </table></div>
          </Card>
          {p && (() => { setCurrency(p.currency); return (
            <Card title="Measure this campaign">
              <div className="mb-4 flex flex-wrap items-center gap-3 text-sm">
                <span>{p.sent.toLocaleString('en-US')} sent a discount, {p.held_back.toLocaleString('en-US')} held back.</span>
                <button type="button" onClick={download} className="inline-flex items-center gap-1.5 text-accent hover:underline">
                  <Download size={14} aria-hidden="true" />Download this plan again</button>
              </div>
              {p.results && <div className="mb-5"><Measured r={p.results} /></div>}
              <Upload_ key={p.plan_id} shopId={shop.id} planId={p.plan_id} onDone={() => load(p.plan_id)} />
            </Card>) })()}
        </>)}
    </div>)
}
