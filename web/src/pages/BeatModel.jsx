import { useMemo, useState } from 'react'
import { useData, int, pts } from '../lib/data.js'
import { applyFilters, groupUplift, modelPick } from '../lib/game.js'
import { H1, Loading, Note, Stat } from '../components/ui.jsx'

const START = { channels: [], zips: [], newbie: 'any', womens: 'any', mens: 'any', recency: [1, 12], minHistory: 0 }

function Toggle({ options, value, onChange }) {
  return (
    <div className="flex flex-wrap gap-1">
      {options.map(([v, label]) => {
        const on = Array.isArray(value) ? value.includes(v) : value === v
        const next = Array.isArray(value) ? (on ? value.filter((x) => x !== v) : [...value, v]) : v
        return (
          <button key={v} onClick={() => onChange(next)}
            className={`rounded border px-2.5 py-1 text-sm ${on ? 'border-accent bg-accent text-accent-ink' : 'border-line bg-panel hover:bg-panel2'}`}>
            {label}
          </button>)
      })}
    </div>)
}

function Result({ title, r, color }) {
  const per1000 = r.uplift == null ? null : r.uplift * 1000
  return (
    <div className="rounded-xl border-2 bg-panel p-4" style={{ borderColor: color }}>
      <h3 className="font-semibold">{title}</h3>
      <div className="mt-2 grid grid-cols-2 gap-2">
        <Stat label="Real uplift in this group" value={pts(r.uplift)}
          sub={r.lo == null ? 'not enough emailed and non-emailed customers' : `95% CI ${pts(r.lo)} to ${pts(r.hi)}`} />
        <Stat label="Extra visits per 1,000 emails" value={per1000 == null ? '–' : per1000.toFixed(0)}
          sub={`${int(r.nt)} emailed vs ${int(r.nc)} not`} />
      </div>
    </div>)
}

export default function BeatModel() {
  const { data, error } = useData('hillstrom')
  const [f, setF] = useState(START)
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }))
  const c = data?.columns
  const mine = useMemo(() => (c ? applyFilters(c, f) : []), [c, f])
  const model = useMemo(() => (c && mine.length ? modelPick(c.score, mine.length) : []), [c, mine.length])
  if (!data) return <Loading error={error} />
  const you = groupUplift(mine, c.t, c.y), m = groupUplift(model, c.t, c.y), all = groupUplift(c.t.map((_, i) => i), c.t, c.y)
  const small = you.nt < 100 || you.nc < 100
  const verdict = you.uplift == null || m.uplift == null ? null
    : you.lo > m.hi ? 'You beat the model.' : m.lo > you.hi ? 'The model wins.' : "Too close to call: the confidence intervals overlap."
  return (
    <div className="space-y-6">
      <H1 sub={`You are the marketing manager. Pick which customers get the ${data.treatment.toLowerCase()} campaign using what you know about them. Then see the real effect, measured on ${int(data.n)} held-out customers from a randomized experiment, against the model's pick of the same size.`}>
        Beat the model
      </H1>
      <div className="grid gap-4 rounded-xl border border-line bg-panel p-4 md:grid-cols-2">
        <div className="space-y-3">
          <div><div className="mb-1 text-sm font-medium">Channel they bought through</div>
            <Toggle options={[['Web', 'Web'], ['Phone', 'Phone'], ['Multichannel', 'Multichannel']]} value={f.channels} onChange={set('channels')} /></div>
          <div><div className="mb-1 text-sm font-medium">Area</div>
            <Toggle options={[['Urban', 'Urban'], ['Surburban', 'Suburban'], ['Rural', 'Rural']]} value={f.zips} onChange={set('zips')} /></div>
          <div><div className="mb-1 text-sm font-medium">New customer (last 12 months)</div>
            <Toggle options={[['any', 'Any'], ['1', 'Yes'], ['0', 'No']]} value={f.newbie} onChange={set('newbie')} /></div>
        </div>
        <div className="space-y-3">
          <div><div className="mb-1 text-sm font-medium">Bought women's items before</div>
            <Toggle options={[['any', 'Any'], ['1', 'Yes'], ['0', 'No']]} value={f.womens} onChange={set('womens')} /></div>
          <div><div className="mb-1 text-sm font-medium">Bought men's items before</div>
            <Toggle options={[['any', 'Any'], ['1', 'Yes'], ['0', 'No']]} value={f.mens} onChange={set('mens')} /></div>
          <label className="block text-sm"><span className="font-medium">Last purchase at most {f.recency[1]} months ago</span>
            <input type="range" min={1} max={12} value={f.recency[1]} className="w-full"
              onChange={(e) => set('recency')([1, Number(e.target.value)])} /></label>
          <label className="block text-sm"><span className="font-medium">Spent at least ${f.minHistory} last year</span>
            <input type="range" min={0} max={1000} step={25} value={f.minHistory} className="w-full"
              onChange={(e) => set('minHistory')(Number(e.target.value))} /></label>
        </div>
      </div>
      <p className="text-sm text-muted">Your group: <b>{int(mine.length)}</b> customers ({(100 * mine.length / data.n).toFixed(1)}% of all).
        Emailing everyone gives {pts(all.uplift)} uplift on average.
        <button className="ml-3 underline" onClick={() => setF(START)}>Reset</button></p>
      {small && <Note>Your group is small, so its real uplift is very uncertain. Widen it for a fair comparison.</Note>}
      <div className="grid gap-4 md:grid-cols-2">
        <Result title="Your pick" r={you} color="var(--series-response)" />
        <Result title={`The model's pick (top ${int(model.length)} by predicted uplift)`} r={m} color="var(--series-uplift)" />
      </div>
      {verdict && <p className="text-lg font-semibold">{verdict}</p>}
      <Note>{data.note} Outcome: {data.outcome}. "Real uplift" = visit rate of emailed customers minus visit rate of customers who were randomly not emailed, inside the group.</Note>
    </div>)
}
