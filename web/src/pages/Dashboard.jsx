import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Search, ShieldCheck, Ticket, Timer, TrendingUp, UserPlus, Users } from 'lucide-react'
import { useData, int } from '../lib/data.js'
import { Loading } from '../components/ui.jsx'

// Customer types. Colour = meaning (good / wasted / harmful), always shown with a label.
export const SEGMENTS = {
  persuadable: { label: 'Persuadable', color: 'var(--good)', send: true, help: 'visits because of the coupon' },
  sure_thing: { label: 'Sure thing', color: '#8a857a', help: 'would visit anyway' },
  lost_cause: { label: 'Lost cause', color: '#4a453b', help: 'unlikely either way' },
  sleeping_dog: { label: 'Sleeping dog', color: 'var(--critical)', help: 'contact may put them off' },
}
const pct = (x, d = 1) => `${(x * 100).toFixed(d)}%`

function Card({ title, tag, right, children, className = '' }) {
  return (
    <section className={`rounded-2xl border border-line bg-panel p-5 ${className}`}>
      {(title || right) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-lg font-semibold">{title}
            {tag && <span className={`rounded-md px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide ${tag === 'Simulated'
              ? 'bg-accent-soft text-accent' : 'bg-panel2 text-muted'}`}>{tag}</span>}</h2>
          {right}
        </div>)}
      {children}
    </section>)
}

function Kpi({ Icon, value, label, sub }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-line bg-panel2/60 px-4 py-4">
      <Icon size={22} strokeWidth={1.7} className="mt-0.5 shrink-0 text-accent" aria-hidden="true" />
      <div className="min-w-0">
        <div className="break-words text-xl font-semibold tabular-nums">{value}</div>
        <div className="text-sm text-ink/90">{label}</div>
        {sub && <div className="mt-0.5 text-xs text-muted">{sub}</div>}
      </div>
    </div>)
}

export function SegmentTag({ segment }) {
  const s = SEGMENTS[segment]
  return (
    <span className="inline-flex items-center gap-1.5 rounded-md bg-panel2 px-2 py-0.5 text-xs">
      <span className="h-2 w-2 rounded-full" style={{ background: s.color }} aria-hidden="true" />{s.label}
    </span>)
}

function ProfitChart({ sim }) {
  const series = [['x_learner', 'Uplift model (X-learner)', 'var(--series-uplift)'],
    ['response', 'Buy-likelihood', 'var(--series-response)']]
  // Show the first half: past ~25% both strategies lose money and the lines merge.
  const all = sim.curves.x_learner.share.map((s, i) => ({
    share: s * 100, x_learner: sim.curves.x_learner.profit[i], response: sim.curves.response.profit[i] }))
  const rows = all.filter((r) => r.share <= 50)
  const best = (k) => all.reduce((a, r) => (r[k] > a[k] ? r : a))
  return (
    <>
      <div className="mb-2 flex flex-wrap gap-4 text-sm text-muted">
        {series.map(([k, label, c]) => (
          <span key={k} className="flex items-center gap-2"><span className="h-0.5 w-5 rounded" style={{ background: c }} />{label}</span>))}
      </div>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={rows} margin={{ top: 22, right: 16, bottom: 18, left: 4 }}>
          <CartesianGrid stroke="var(--grid)" vertical={false} />
          <XAxis dataKey="share" type="number" domain={[0, 50]} ticks={[0, 10, 20, 30, 40, 50]} tickFormatter={(v) => `${v}%`}
            stroke="var(--text-secondary)" fontSize={12}
            label={{ value: 'Share of customers sent a coupon (best first)', position: 'insideBottom', offset: -10, fontSize: 12, fill: 'var(--text-secondary)' }} />
          <YAxis stroke="var(--text-secondary)" fontSize={12} tickFormatter={(v) => int(v)} width={52} />
          <ReferenceLine y={0} stroke="#474747" />
          <ReferenceLine x={10} stroke="var(--color-accent)" strokeDasharray="3 3"
            label={{ value: '10% budget', position: 'top', fontSize: 11, fill: 'var(--text-secondary)' }} />
          <Tooltip formatter={(v, k) => [int(v), series.find((s) => s[0] === k)[1]]}
            labelFormatter={(v) => `${Number(v).toFixed(0)}% sent a coupon`} />
          {series.map(([k, , c]) => <Line key={k} dataKey={k} stroke={c} strokeWidth={2} dot={false} isAnimationActive={false} />)}
        </LineChart>
      </ResponsiveContainer>
      <p className="text-xs text-muted">
        Profit per {int(sim.assumptions.scale_to)} customers, in illustrative units: value {sim.assumptions.value_per_extra_outcome} per
        extra visit, cost {sim.assumptions.cost_per_contact} per message. Extra visits are measured on the Criteo test set;
        the money is simulated. Best point: uplift model {int(best('x_learner').x_learner)} at {best('x_learner').share.toFixed(0)}%,
        buy-likelihood {int(best('response').response)} at {best('response').share.toFixed(0)}%. Beyond 50% both keep losing money.
      </p>
    </>)
}

function SegmentDonut({ segments }) {
  const rows = Object.entries(SEGMENTS).map(([k, s]) => ({ key: k, name: s.label, value: segments[k], color: s.color, help: s.help }))
  return (
    <div className="flex flex-wrap items-center gap-6">
      <div className="relative h-48 w-48 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={rows} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="98%" startAngle={90} endAngle={-270}
              stroke="var(--surface)" strokeWidth={2} isAnimationActive={false}>
              {rows.map((r) => <Cell key={r.key} fill={r.color} />)}
            </Pie>
            <Tooltip formatter={(v, n) => [pct(v), n]} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <div className="text-2xl font-semibold tabular-nums">{pct(segments.persuadable)}</div>
          <div className="text-xs text-muted">persuadable</div>
        </div>
      </div>
      <ul className="min-w-44 flex-1 space-y-2 text-sm">
        {rows.map((r) => (
          <li key={r.key} className="flex items-start gap-2">
            <span className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: r.color }} aria-hidden="true" />
            <div className="min-w-0 flex-1"><div className="font-medium">{r.name}</div>
              <div className="text-xs text-muted">{r.help}</div></div>
            <span className="pl-2 tabular-nums">{pct(r.value)}</span>
          </li>))}
      </ul>
    </div>)
}

function CustomerTable({ customers }) {
  const [q, setQ] = useState('')
  const [seg, setSeg] = useState('all')
  const [all, setAll] = useState(false)
  const matches = useMemo(() => customers.filter((c) =>
    (seg === 'all' || c.precomputed.segment === seg) && String(c.id).includes(q.trim()))
    .sort((a, b) => b.precomputed.uplift - a.precomputed.uplift), [customers, q, seg])
  const rows = all ? matches : matches.slice(0, 10)
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-2">
        <label className="flex min-w-56 flex-1 items-center gap-2 rounded-lg border border-line bg-panel2 px-3 py-2 text-sm">
          <Search size={16} className="text-muted" aria-hidden="true" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search customer ID"
            className="w-full bg-transparent outline-none placeholder:text-muted" />
        </label>
        <div className="flex flex-wrap gap-1">
          {[['all', 'All types'], ...Object.entries(SEGMENTS).map(([k, s]) => [k, s.label])].map(([k, label]) => (
            <button key={k} onClick={() => setSeg(k)}
              className={`rounded-lg border px-3 py-2 text-sm ${seg === k ? 'border-accent bg-accent-soft text-ink' : 'border-line text-muted hover:text-ink'}`}>
              {label}</button>))}
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm tabular-nums">
          <thead className="text-left text-xs uppercase tracking-wide text-muted">
            <tr className="border-b border-line">
              <th className="py-2 pr-4 font-medium">Customer</th><th className="py-2 pr-4 font-medium">Predicted uplift</th>
              <th className="py-2 pr-4 font-medium">P(visit) without coupon</th><th className="py-2 pr-4 font-medium">Type (estimate)</th>
              <th className="py-2 font-medium">Decision</th></tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id} className="border-b border-line/60 last:border-0 hover:bg-panel2/50">
                <td className="py-2.5 pr-4">#{c.id}</td>
                <td className="py-2.5 pr-4">{(c.precomputed.uplift * 100).toFixed(2)} pts</td>
                <td className="py-2.5 pr-4">{(c.precomputed.p_without_coupon * 100).toFixed(2)}%</td>
                <td className="py-2.5 pr-4"><SegmentTag segment={c.precomputed.segment} /></td>
                <td className="py-2.5">{c.precomputed.send_coupon
                  ? <span className="rounded-md bg-accent px-2 py-0.5 text-xs font-medium text-accent-ink">Send</span>
                  : <span className="text-muted">Don't send</span>}</td>
              </tr>))}
            {!rows.length && <tr><td colSpan={5} className="py-6 text-center text-muted">No customers match.</td></tr>}
          </tbody>
        </table>
      </div>
      {matches.length > 10 && (
        <button onClick={() => setAll((v) => !v)} className="mt-3 text-sm text-accent hover:underline">
          {all ? 'Show top 10' : `Show all ${matches.length}`}</button>)}
    </>)
}

export default function Dashboard() {
  const { data, error } = useData('dashboard')
  const { data: cust } = useData('customers')
  if (!data) return <Loading error={error} />
  const { real: R, simulated: S } = data
  const P = R.paired_uplift_at_10
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold">Dashboard</h1>
          <p className="mt-1 max-w-2xl text-muted">
            Who should get a coupon? The model estimates how much a coupon changes each customer's chance of visiting,
            and sends coupons only where it makes a difference.
          </p>
        </div>
        <Link to="/new-customer" className="inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-accent-ink hover:brightness-110">
          <UserPlus size={17} aria-hidden="true" />Score a customer</Link>
      </div>

      <Card title="Last scoring run" tag="Real" right={<span className="text-xs text-muted">model {data.model}</span>}>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">
          <Kpi Icon={Users} value={int(R.customers_scored)} label="Customers scored" sub="Criteo users, whole dataset" />
          <Kpi Icon={Ticket} value={pct(R.coupon_share)} label="Get a coupon" sub="top by predicted uplift" />
          <Kpi Icon={ShieldCheck} value={pct(R.holdout_share)} label="Kept as holdout" sub="never contacted, to keep measuring" />
          <Kpi Icon={TrendingUp} value={`${(R.test_uplift_at_10 * 100).toFixed(2)} pts`} label="Real uplift, top 10%"
            sub={`on ${(R.n_test / 1e6).toFixed(2)}M held-out test users`} />
          <Kpi Icon={Timer} value={`${Math.round(R.batch_seconds)} s`} label="Batch scoring time"
            sub={`${int(R.rows_per_second)} customers/s, ${R.workers} workers`} />
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="Profit as you send more coupons" tag="Simulated" className="lg:col-span-3">
          <ProfitChart sim={S} />
        </Card>
        <Card title="Customer types" tag="Estimated" className="lg:col-span-2">
          <SegmentDonut segments={R.segments} />
          <p className="mt-4 text-xs text-muted">Share of all {int(R.customers_scored)} scored users. Types are model
            estimates: no one is ever seen both with and without a coupon.</p>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Versus the usual targeting" tag="Real">
          <p className="text-sm text-muted">Same 10% budget, same held-out customers. Real uplift = visit rate of contacted
            users minus that of randomly uncontacted users.</p>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-panel2/60 p-4"><div className="text-xs text-muted">Uplift model</div>
              <div className="text-2xl font-semibold tabular-nums">{(P.a * 100).toFixed(2)} pts</div></div>
            <div className="rounded-xl bg-panel2/60 p-4"><div className="text-xs text-muted">Buy-likelihood targeting</div>
              <div className="text-2xl font-semibold tabular-nums">{(P.b * 100).toFixed(2)} pts</div></div>
          </div>
          <p className="mt-3 text-sm">Gain <span className="font-semibold">+{(P.diff * 100).toFixed(2)} pts</span>{' '}
            <span className="text-muted">(95% CI {(P.diff_ci_low * 100).toFixed(2)} to {(P.diff_ci_high * 100).toFixed(2)};
              ahead in {(P.share_of_replicates_a_wins * 100).toFixed(0)}% of {P.n_boot} resamples)</span></p>
          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-4 text-sm">
            <div><div className="text-xs text-muted">Wasted coupons at 10% <span className="text-accent">(simulated)</span></div>
              <div className="tabular-nums">{pct(S.x_learner.wasted_share, 0)} vs {pct(S.response.wasted_share, 0)}</div></div>
            <div><div className="text-xs text-muted">Profit per {int(S.assumptions.scale_to)} <span className="text-accent">(simulated)</span></div>
              <div className="tabular-nums">{int(S.x_learner.profit)} vs {int(S.response.profit)}</div></div>
          </div>
          <a href="./evidence.html" target="_blank" rel="noreferrer" className="mt-4 inline-block text-sm text-accent hover:underline">See the evidence document</a>
        </Card>
        <Card title="Models in the registry">
          <ul className="space-y-3">
            {data.models.map((m) => (
              <li key={m.ref} className="flex items-start gap-3 rounded-xl bg-panel2/60 p-3">
                <span className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full bg-accent" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <code className="text-sm">{m.ref}</code>
                    <span className="rounded-md bg-panel px-2 py-0.5 text-[11px] text-muted">
                      {m.production ? 'Production: batch + /score' : 'Live form: /score/readable'}</span>
                  </div>
                  <div className="mt-1 text-xs text-muted">{m.dataset}, trained on {int(m.n_fit)} customers, test {m.headline}</div>
                </div>
              </li>))}
          </ul>
          <div className="mt-5 border-t border-line pt-4">
            <h3 className="mb-2 text-sm font-medium">Recent batch runs</h3>
            <ul className="space-y-1.5 text-sm tabular-nums">
              {data.batch_runs.map((r) => (
                <li key={r.run_id} className="flex justify-between gap-2"><span className="text-muted">{r.run_id}</span>
                  <span>{int(r.rows)} rows, {r.workers} workers, {r.seconds} s</span></li>))}
            </ul>
          </div>
        </Card>
      </div>

      <Card title="Scored test customers" tag="Real model output"
        right={<Link to="/score" className="text-sm text-accent hover:underline">Score one live</Link>}>
        {cust ? <CustomerTable customers={cust.customers} /> : <Loading />}
        <p className="mt-3 text-xs text-muted">Held-out Criteo users the model never saw in training. Their 12 features are
          anonymised by Criteo, so to try your own customer use "Score a customer".</p>
      </Card>
    </div>)
}
