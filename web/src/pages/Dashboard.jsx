import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { CircleDollarSign, ClipboardList, ShoppingBag, Ticket, UserCheck, Users } from 'lucide-react'
import { apiFetch } from '../lib/api.js'
import { headline, money, setCurrency } from '../lib/plan.js'
import { TRUST, useCurrentShop } from '../lib/shops.js'
import { TYPES, TYPE_BY_LABEL, TypeTag } from '../components/types.jsx'
import { Compare, ProfitCurve } from './Plan.jsx'

// The selected shop at a glance: its model, and its latest campaign plan.

function Card({ title, tag, children, className = '' }) {
  return (
    <section className={`rounded-2xl border border-line bg-panel p-5 ${className}`}>
      {title && <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold">{title}
        {tag && <span className="rounded-md bg-accent-soft px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide text-accent">{tag}</span>}</h2>}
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

function TypesDonut({ types }) {
  const total = Object.values(types).reduce((a, b) => a + b, 0) || 1
  const rows = Object.entries(types).map(([label, n]) => ({ label, n, color: TYPES[TYPE_BY_LABEL[label]].color }))
  const worth = types['Worth a discount'] ?? 0
  return (
    <div className="flex flex-wrap items-center gap-6">
      <div className="relative h-44 w-44 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={rows} dataKey="n" nameKey="label" innerRadius="62%" outerRadius="98%" startAngle={90} endAngle={-270}
              stroke="var(--surface)" strokeWidth={2} isAnimationActive={false}>
              {rows.map((r) => <Cell key={r.label} fill={r.color} />)}
            </Pie>
            <Tooltip formatter={(v, n) => [`${v.toLocaleString('en-US')} (${((v / total) * 100).toFixed(0)}%)`, n]} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <div className="text-2xl font-semibold tabular-nums">{((worth / total) * 100).toFixed(0)}%</div>
          <div className="text-xs text-muted">worth a discount</div>
        </div>
      </div>
      <ul className="min-w-44 flex-1 space-y-2 text-sm">
        {rows.map((r) => (
          <li key={r.label} className="flex items-start gap-2">
            <span className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: r.color }} aria-hidden="true" />
            <div className="min-w-0 flex-1"><div className="font-medium">{r.label}</div>
              <div className="text-xs text-muted">{TYPES[TYPE_BY_LABEL[r.label]].help}</div></div>
            <span className="pl-2 tabular-nums">{r.n.toLocaleString('en-US')}</span>
          </li>))}
      </ul>
    </div>)
}

function ShopFacts({ card }) {
  const t = TRUST[card.trust.level]
  const s = card.settings
  return (
    <Card title="This shop's model">
      <div className="space-y-2 text-sm">
        <p><span className={`rounded px-1.5 text-xs ${t.cls}`}>{t.label}</span> {card.trust.text}</p>
        <p className="text-muted">Learned from {card.data.n_rows.toLocaleString('en-US')} customers in a past campaign
          ({(card.data.treated_share * 100).toFixed(0)}% got a discount), using {card.spec.length} details per customer.
          Tested on {card.data.n_test.toLocaleString('en-US')} customers it never saw.</p>
        <p className="text-muted">Settings: average order {money(s.order_value)}, margin {(s.margin * 100).toFixed(0)}%,
          discount {(s.discount * 100).toFixed(0)}%, contact cost {money(s.contact_cost)}.</p>
        {card.simulated && <p className="text-accent">Simulated shop: shows how the tool works, not real customers.</p>}
      </div>
    </Card>)
}

export default function Dashboard() {
  const { shop, error } = useCurrentShop()
  const [card, setCard] = useState(null)
  const [plan, setPlan] = useState(undefined)

  useEffect(() => {
    if (!shop) return
    setCard(null); setPlan(undefined)
    apiFetch(`/shops/${shop.id}`).then((r) => r.json()).then(setCard)
    apiFetch(`/shops/${shop.id}/plan`).then((r) => (r.ok ? r.json() : null)).then(setPlan).catch(() => setPlan(null))
  }, [shop])

  if (error) return <p className="text-sm">The API isn't reachable ({error.message}). Start it with <code>python -m uvicorn api.main:app --port 8000</code>.</p>
  if (!card || plan === undefined) return <p className="text-muted">Loading…</p>
  setCurrency(card.settings.currency)
  const p = plan?.plan

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="flex flex-wrap items-center gap-2 text-3xl font-semibold">{card.shop.name}</h1>
          <p className="mt-1 max-w-2xl text-muted">{card.shop.description}</p>
        </div>
        <div className="flex gap-2">
          <Link to="/plan" className="inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-accent-ink hover:brightness-110">
            <ClipboardList size={17} aria-hidden="true" />Plan a campaign</Link>
          <Link to="/new-customer" className="inline-flex items-center gap-2 rounded-lg border border-line px-4 py-2.5 text-sm hover:border-accent">
            <UserCheck size={17} aria-hidden="true" />Check one customer</Link>
        </div>
      </div>

      {!plan ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="No campaign planned yet">
            <p className="text-sm text-muted">Upload your customer list on <Link to="/plan" className="text-accent hover:underline">Plan a campaign</Link> to
              see who is worth a discount, who would buy anyway, and what the campaign should cost and earn.</p>
          </Card>
          <ShopFacts card={card} />
        </div>
      ) : (
        <>
          <Card title={plan.example ? 'Example plan' : 'Your latest plan'} tag={card.simulated ? 'Simulated shop' : 'Estimate'}>
            {plan.example && <p className="mb-3 text-sm text-muted">Made from the shop's sample list. <Link to="/plan" className="text-accent hover:underline">Plan
              your own campaign</Link> to replace it.</p>}
            <p className="mb-4 text-sm">{headline(plan)} <span className="text-muted">({plan.file}, {new Date(plan.created_at).toLocaleString()})</span></p>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <Kpi Icon={Users} value={plan.n.toLocaleString('en-US')} label="Customers in the list" />
              <Kpi Icon={Ticket} value={p.customers.toLocaleString('en-US')} label="Get a discount"
                sub={plan.budget < plan.n ? `budget ${plan.budget.toLocaleString('en-US')}` : 'no budget limit'} />
              <Kpi Icon={ShoppingBag} value={p.extra_purchases.toFixed(0)} label="Extra orders expected" sub="orders the discount causes" />
              <Kpi Icon={Ticket} value={money(p.discount_cost)} label="Cost of discounts" sub="paid on every discounted order" />
              <Kpi Icon={CircleDollarSign} value={money(p.expected_profit, true)} label="Expected profit"
                sub={`vs ${money(plan.most_likely_buyers.expected_profit, true)} for most likely buyers`} />
            </div>
          </Card>
          <div className="grid gap-6 lg:grid-cols-5">
            <Card title="Profit as you send more discounts" className="lg:col-span-3"><ProfitCurve curve={plan.curve} sent={p.customers} /></Card>
            <Card title="Your customers" className="lg:col-span-2"><TypesDonut types={plan.types} /></Card>
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="Compared with the usual ways"><Compare plan={plan} /></Card>
            <ShopFacts card={card} />
          </div>
          <Card title="Top customers to send a discount to">
            <div className="overflow-x-auto">
              <table className="w-full text-sm tabular-nums">
                <thead className="text-left text-xs uppercase tracking-wide text-muted"><tr className="border-b border-line">
                  {['Customer', 'Type', 'Chance to buy', 'With discount', 'Expected gain', 'Main reason'].map((h) => <th key={h} className="py-2 pr-4 font-medium">{h}</th>)}</tr></thead>
                <tbody>{plan.top.filter((r) => r.decision === 'Send discount').map((r, i) => (
                  <tr key={i} className="border-b border-line/60 last:border-0">
                    <td className="py-2 pr-4">{r.customer}</td><td className="py-2 pr-4"><TypeTag type={r.type} /></td>
                    <td className="py-2 pr-4">{(r.chance_without * 100).toFixed(1)}%</td><td className="py-2 pr-4">{(r.chance_with * 100).toFixed(1)}%</td>
                    <td className="py-2 pr-4">{money(r.expected_gain, true)}</td><td className="py-2 text-muted">{r.main_reason}</td>
                  </tr>))}</tbody>
              </table>
            </div>
            <Link to="/plan" className="mt-3 inline-block text-sm text-accent hover:underline">Make a new plan</Link>
          </Card>
        </>)}
    </div>)
}
