import { useEffect, useMemo, useRef, useState } from 'react'
import { useData, int, pts } from '../lib/data.js'
import { campaignResult, groupOf, targetedSet } from '../lib/campaign.js'
import { H1, Loading, Note, Stat, Swatch } from '../components/ui.jsx'

const COLS = 30
const GROUP_STYLE = {
  persuadable: { fill: 'var(--good)', label: 'Bought because of the coupon' },
  sure_thing: { fill: 'var(--wasted)', label: 'Would have bought anyway (wasted coupon)' },
  sleeping_dog: { fill: 'var(--critical)', label: 'Bought less because contacted' },
  lost_cause: { fill: 'var(--surface)', ring: '#8a857a', label: "Didn't buy either way (wasted coupon)" },
}

function DotField({ dots, targeted }) {
  const n = dots.y0.length, rows = Math.ceil(n / COLS), s = 14
  return (
    <svg viewBox={`0 0 ${COLS * s} ${rows * s}`} className="w-full" role="img"
      aria-label={`${n} customers, ${targeted.size} targeted`}>
      {dots.y0.map((_, i) => {
        const on = targeted.has(i)
        const g = GROUP_STYLE[groupOf(dots.y0[i], dots.y1[i])]
        return (
          <circle key={i} cx={(i % COLS) * s + s / 2} cy={Math.floor(i / COLS) * s + s / 2} r={on ? 5 : 3.5}
            fill={on ? g.fill : 'var(--idle)'} stroke={on && g.ring ? g.ring : 'none'} strokeWidth={1.5}
            style={{ transition: 'r 200ms, fill 200ms' }} />
        )
      })}
    </svg>
  )
}

function Panel({ title, sub, dots, ranks, budget, step, a }) {
  const targeted = useMemo(() => targetedSet(ranks, budget, step), [ranks, budget, step])
  const r = campaignResult(dots, targeted, a)
  return (
    <div className="rounded-xl border border-line bg-panel p-4">
      <h2 className="font-semibold">{title}</h2>
      <p className="mb-3 text-sm text-muted">{sub}</p>
      <DotField dots={dots} targeted={targeted} />
      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Money spent" value={int(r.spend)} sub={`${r.sent} coupons, ${r.redeemed} redeemed`} />
        <Stat label="Extra orders" value={r.extra >= 0 ? `+${r.extra}` : r.extra} sub="caused by the coupon" />
        <Stat label="Wasted on sure things" value={r.wasted} sub="would have bought anyway" />
        <Stat label="Profit" value={int(r.profit)} sub="simulated" />
      </div>
    </div>
  )
}

export default function Replay() {
  const { data, error } = useData('replay')
  const { data: proof } = useData('proof')
  const [step, setStep] = useState(0)
  const timer = useRef(null)
  useEffect(() => () => clearInterval(timer.current), [])
  if (!data) return <Loading error={error} />
  const { dots, summary: S, assumptions: a } = data
  const budget = Math.round(dots.y0.length * S.budget_share)
  const run = () => {
    clearInterval(timer.current); setStep(0)
    timer.current = setInterval(() => setStep((s) => {
      if (s >= budget) { clearInterval(timer.current); return s }
      return s + 2
    }), 25)
  }
  const exp = (k) => S[k]
  const visit = proof?.criteo_full_visit?.paired?.x_learner_minus_response?.uplift_at_10
  return (
    <div className="space-y-6">
      <H1 sub="Most campaigns send coupons to the people most likely to buy. Many of them would have bought anyway. Uplift modelling targets the people a coupon actually changes.">
        Same budget, same customers, two ways to spend it
      </H1>
      <div className="flex flex-wrap items-center gap-4">
        <button onClick={run} className="rounded-lg bg-accent px-5 py-2.5 font-medium text-accent-ink hover:brightness-110">
          {step === 0 ? 'Run campaign' : 'Run again'}
        </button>
        <span className="text-sm text-muted">
          {dots.y0.length} customers, {budget} coupons ({S.budget_share * 100}% of customers).
          Coupon {a.coupon_value}, margin per order {a.margin_per_order}, sending cost {a.contact_cost}.
        </span>
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
        {Object.values(GROUP_STYLE).map((g) => (
          <span key={g.label} className="flex items-center gap-1.5"><Swatch color={g.fill} ring={g.ring} />{g.label}</span>))}
        <span className="flex items-center gap-1.5"><Swatch color="var(--idle)" />Not targeted</span>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Buy-likelihood targeting" sub="Coupons go to the customers most likely to buy."
          dots={dots} ranks={dots.rank_buy_likelihood} budget={budget} step={step} a={a} />
        <Panel title="Uplift targeting (X-learner)" sub="Coupons go to the customers the coupon is most likely to change."
          dots={dots} ranks={dots.rank_uplift} budget={budget} step={step} a={a} />
      </div>
      <Note>{data.note} Every customer's behaviour with and without a coupon is known, which is impossible with real customers.</Note>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-line bg-panel p-4 text-sm">
          <h3 className="mb-2 font-semibold">Over all {int(S.n_customers)} synthetic test customers (expected values)</h3>
          <table className="w-full tabular-nums">
            <thead className="text-left text-muted"><tr><th>Top {S.budget_share * 100}% by…</th><th>Extra orders</th><th>Orders that would happen anyway</th></tr></thead>
            <tbody>
              <tr><td>Buy-likelihood</td><td>{int(exp('buy_likelihood').extra_orders)}</td><td>{int(exp('buy_likelihood').orders_anyway)}</td></tr>
              <tr><td>Uplift (X-learner)</td><td>{int(exp('uplift').extra_orders)}</td><td>{int(exp('uplift').orders_anyway)}</td></tr>
            </tbody>
          </table>
        </div>
        <div className="rounded-xl border border-line bg-panel p-4 text-sm">
          <h3 className="mb-2 font-semibold">On real data: Criteo, 14.0M users (randomized trial)</h3>
          {visit ? (<p>Targeting the top 10%, the X-learner found <b>{pts(visit.a)}</b> of real visit uplift against <b>{pts(visit.b)}</b> for
            buy-likelihood targeting: a gain of {pts(visit.diff)} (95% CI {pts(visit.diff_ci_low)} to {pts(visit.diff_ci_high)}).
            For purchases, buy-likelihood targeting did slightly better. <a className="underline" href="./evidence.html" target="_blank" rel="noreferrer">See the evidence</a>.</p>) : <Loading />}
        </div>
      </div>
    </div>
  )
}
