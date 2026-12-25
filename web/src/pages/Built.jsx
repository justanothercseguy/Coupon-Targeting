import { useData, int, fmt, pts } from '../lib/data.js'
import { H1, Loading } from '../components/ui.jsx'

const BOXES = [
  ['Config (YAML)', 'seeded'], ['Train + tune', 'LightGBM, S/T/X-learners'], ['Evaluate', 'Qini, CIs, 5 seeds'],
  ['Model registry', 'versioned files + card'], ['FastAPI', 'score 1 or a batch'], ['Batch scoring', 'parallel, resumable'],
]

function Diagram() {
  const w = 150, gap = 26, h = 56
  return (
    <svg viewBox={`0 0 ${BOXES.length * (w + gap) - gap} ${h + 4}`} className="w-full" role="img" aria-label="Pipeline from config to serving">
      <defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#8a857a" /></marker></defs>
      {BOXES.map(([t, s], i) => { const x = i * (w + gap); return (
        <g key={t}>
          <rect x={x} y={2} width={w} height={h} rx={8} fill="#211e16" stroke="#3d382c" />
          <text x={x + w / 2} y={26} textAnchor="middle" fontSize="13" fontWeight="600" fill="#f2efe8">{t}</text>
          <text x={x + w / 2} y={44} textAnchor="middle" fontSize="11" fill="#a39d90">{s}</text>
          {i < BOXES.length - 1 && <line x1={x + w + 2} y1={h / 2 + 2} x2={x + w + gap - 3} y2={h / 2 + 2} stroke="#8a857a" markerEnd="url(#arr)" />}
        </g>) })}
    </svg>)
}

export default function Built() {
  const { data, error } = useData('built')
  if (!data) return <Loading error={error} />
  const { card, latency: L, batch } = data
  const runs = Object.entries(batch).filter(([, v]) => v.wall_seconds && v.rows_scored_this_run)
  return (
    <div className="space-y-6">
      <H1 sub="Everything below is generated from the registry, the latency benchmark and the batch-run manifests.">How it's built</H1>
      <section className="rounded-xl border border-line bg-panel p-4"><Diagram /></section>
      <section className="rounded-xl border border-line bg-panel p-4 text-sm">
        <h2 className="mb-2 font-semibold">Served model</h2>
        <p>Registry version <code>{card.ref}</code> (git {card.git_commit}), trained on {int(card.data.n_fit)} customers.
          Test set ({int(card.data.n_test)} customers): Qini {fmt(card.metrics.qini, 4)}, real uplift in the top 10% {pts(card.metrics.uplift_at_10)}.
          Decision: send a coupon to the top {(card.decision_rules.target_share * 100).toFixed(1)}% by predicted uplift; a 5% random holdout never gets one, so real impact can still be measured after launch.</p>
      </section>
      <section className="rounded-xl border border-line bg-panel p-4 text-sm">
        <h2 className="mb-2 font-semibold">API latency</h2>
        <p className="mb-2 text-muted">{L.setup.where}, {L.setup.cpu_count} CPU cores.</p>
        <table className="tabular-nums [&_td]:pr-6 [&_th]:pr-6 [&_td]:py-0.5"><thead className="text-left text-muted"><tr><th className="pr-6">Request</th><th className="pr-6">p50</th><th className="pr-6">p95</th><th className="pr-6">p99</th><th>Customers/s</th></tr></thead>
          <tbody><tr><td className="pr-6">1 customer</td><td>{L.single.p50_ms} ms</td><td>{L.single.p95_ms} ms</td><td>{L.single.p99_ms} ms</td><td>–</td></tr>
            {Object.entries(L.batch).map(([k, v]) => <tr key={k}><td>{k} customers</td><td>{v.p50_ms} ms</td><td>{v.p95_ms} ms</td><td>{v.p99_ms} ms</td><td>{int(v.customers_per_second)}</td></tr>)}</tbody></table>
      </section>
      <section className="rounded-xl border border-line bg-panel p-4 text-sm">
        <h2 className="mb-2 font-semibold">Batch scoring</h2>
        <table className="tabular-nums [&_td]:pr-6 [&_th]:pr-6 [&_td]:py-0.5"><thead className="text-left text-muted"><tr><th className="pr-6">Run</th><th className="pr-6">Customers</th><th className="pr-6">Workers</th><th className="pr-6">Time</th><th>Customers/s</th></tr></thead>
          <tbody>{runs.map(([k, v]) => <tr key={k}><td className="pr-6">{k}</td><td>{int(v.rows)}</td><td>{v.workers}</td><td>{v.wall_seconds} s</td><td>{int(v.rows_per_second)}</td></tr>)}</tbody></table>
        {batch.full_w4_segments && <p className="mt-2">Full run: {(batch.full_w4_segments.send_coupon * 100).toFixed(2)}% of customers get a coupon; {(batch.full_w4_segments.holdout * 100).toFixed(2)}% are in the holdout.</p>}
      </section>
    </div>)
}
