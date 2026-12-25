import { useState } from 'react'
import { useData, pts } from '../lib/data.js'
import { H1, Loading, Note, Stat } from '../components/ui.jsx'
import { API } from '../lib/api.js'

const SEGMENT = {
  persuadable: ['Persuadable', 'The coupon is likely to change their behaviour.'],
  sure_thing: ['Sure thing', 'Likely to visit anyway: a coupon would mostly be wasted.'],
  lost_cause: ['Lost cause', 'Unlikely to respond either way.'],
  sleeping_dog: ['Sleeping dog', 'Contact may make them less likely to visit.'],
}

export default function Score() {
  const { data, error } = useData('customers')
  const [sel, setSel] = useState(0)
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  if (!data) return <Loading error={error} />
  const c = data.customers[sel]
  const score = async () => {
    setBusy(true)
    const t0 = performance.now()
    try {
      const r = await fetch(`${API}/score`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(c.features) })
      if (!r.ok) throw new Error(`API answered ${r.status}`)
      setRes({ ...(await r.json()), source: `live API, ${(performance.now() - t0).toFixed(0)} ms round trip` })
    } catch (e) {
      setRes({ ...c.precomputed, source: `precomputed (API not reachable at ${API}: ${e.message})` })
    } finally { setBusy(false) }
  }
  const seg = res && SEGMENT[res.segment]
  return (
    <div className="space-y-6">
      <H1 sub={`Pick a held-out Criteo user (never seen in training) and score them with the production model (${data.model}).`}>Score a customer</H1>
      <div className="flex flex-wrap items-center gap-3">
        <select value={sel} onChange={(e) => { setSel(Number(e.target.value)); setRes(null) }}
          className="rounded border border-line bg-panel px-2 py-1.5 text-sm">
          {data.customers.map((x, i) => <option key={x.id} value={i}>Customer #{x.id}</option>)}
        </select>
        <button onClick={score} disabled={busy} className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-50">
          {busy ? 'Scoring…' : 'Score'}
        </button>
      </div>
      <details className="rounded-lg border border-line bg-panel p-3 text-sm">
        <summary className="cursor-pointer text-muted">Features sent to the API (12 anonymised Criteo features)</summary>
        <pre className="mt-2 overflow-x-auto text-xs">{JSON.stringify(c.features)}</pre>
      </details>
      {res && (
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            <Stat label="Predicted uplift" value={pts(res.uplift)} sub="change in visit probability" />
            <Stat label="P(visit) without coupon" value={`${(res.p_without_coupon * 100).toFixed(2)}%`} />
            <Stat label="P(visit) with coupon" value={`${(res.p_with_coupon * 100).toFixed(2)}%`} />
            <Stat label="Decision" value={res.send_coupon ? 'Send coupon' : "Don't send"} />
          </div>
          <p><b>{seg[0]}.</b> {seg[1]} <span className="text-muted">(estimated, not observed)</span></p>
          <p className="text-xs text-muted">Source: {res.source}</p>
        </div>)}
      <Note>The predicted uplift comes from the X-learner's own uplift model, so it is not exactly the difference of the two probabilities shown (those come from its outcome models).</Note>
    </div>)
}
