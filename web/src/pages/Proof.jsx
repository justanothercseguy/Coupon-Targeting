import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useData, fmt, pts, MODEL_COLORS, MODEL_LABELS, int } from '../lib/data.js'
import { H1, Loading, Note } from '../components/ui.jsx'

const RUNS = ['criteo_full_visit', 'criteo_full_conversion', 'hillstrom_visit_seeds', 'synthetic_seeds']
const ORDER = ['x_learner', 's_learner', 't_learner', 'class_transformation', 'response', 'random']
const axis = { stroke: 'var(--text-secondary)', fontSize: 12 }

function QiniChart({ run }) {
  const models = ORDER.filter((m) => run.models[m])
  // Each model's curve is sampled at its own x positions (tied scores are
  // kept together), so every line gets its own data instead of a shared grid.
  const series = Object.fromEntries(models.map((m) => {
    const c = run.models[m].curve
    return [m, c.share.map((s, i) => ({ share: s * 100, value: c.value[i] }))]
  }))
  return (
    <ResponsiveContainer width="100%" height={320}>
      <LineChart margin={{ top: 8, right: 16, bottom: 20, left: 8 }}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="share" type="number" domain={[0, 100]} allowDuplicatedCategory={false} tickFormatter={(v) => `${v}%`} {...axis}
          label={{ value: 'Share of customers targeted (best first)', position: 'insideBottom', offset: -12, fontSize: 12 }} />
        <YAxis {...axis} tickFormatter={(v) => int(v)} label={{ value: 'Extra outcomes (Qini)', angle: -90, position: 'insideLeft', fontSize: 12 }} />
        <Tooltip formatter={(v, k) => [int(v), MODEL_LABELS[k]]} labelFormatter={(v) => `${Number(v).toFixed(1)}% targeted`} />
        <Legend formatter={(k) => MODEL_LABELS[k]} verticalAlign="top" height={30} />
        {models.map((m) => <Line key={m} name={m} data={series[m]} dataKey="value" dot={false} strokeWidth={2} stroke={MODEL_COLORS[m]} isAnimationActive={false} />)}
      </LineChart>
    </ResponsiveContainer>)
}

function Deciles({ run, model }) {
  const d = run.models[model].deciles
  const rows = d.bin.map((b, i) => ({ bin: b, predicted: d.predicted_uplift[i] * 100, actual: d.actual_uplift[i] == null ? null : d.actual_uplift[i] * 100 }))
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={rows} margin={{ top: 8, right: 16, bottom: 20, left: 8 }} barGap={2}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="bin" {...axis} label={{ value: 'Decile of predicted score (1 = top)', position: 'insideBottom', offset: -12, fontSize: 12 }} />
        <YAxis {...axis} tickFormatter={(v) => `${v.toFixed(1)}`} label={{ value: 'Uplift (pts)', angle: -90, position: 'insideLeft', fontSize: 12 }} />
        <ReferenceLine y={0} stroke="var(--text-secondary)" />
        <Tooltip formatter={(v, k) => [v == null ? 'no data in this bin' : `${Number(v).toFixed(2)} pts`, k === 'actual' ? 'Actual (treated − control)' : 'Predicted']} />
        <Legend verticalAlign="top" height={30} formatter={(k) => (k === 'actual' ? 'Actual (treated − control)' : 'Predicted')} />
        {model !== 'response' && model !== 'random' && <Bar dataKey="predicted" fill="var(--series-random)" radius={[4, 4, 0, 0]} isAnimationActive={false} />}
        <Bar dataKey="actual" fill={MODEL_COLORS[model]} radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>)
}

const ms = (m) => (m ? `${fmt(m.mean)} ± ${fmt(m.sd)}` : '–')
const msPts = (m) => (m ? `${(m.mean * 100).toFixed(2)} ± ${(m.sd * 100).toFixed(2)}` : '–')

export default function Proof() {
  const { data, error } = useData('proof')
  const [key, setKey] = useState(RUNS[0])
  const [dec, setDec] = useState('x_learner')
  if (!data) return <Loading error={error} />
  const run = data[key]
  const models = ORDER.filter((m) => run.models[m])
  const hasPehe = models.some((m) => run.models[m].pehe)
  return (
    <div className="space-y-6">
      <H1 sub="All numbers are from held-out test sets of randomized experiments, averaged over 5 random splits and retrainings (mean ± sd). Brackets are 95% bootstrap intervals on split 0.">Proof</H1>
      <div className="flex flex-wrap gap-1">
        {RUNS.map((r) => (
          <button key={r} onClick={() => setKey(r)}
            className={`rounded border px-3 py-1.5 text-sm ${r === key ? 'border-accent bg-accent text-accent-ink' : 'border-line bg-panel'}`}>{data[r].label}</button>))}
      </div>
      <p className="text-sm text-muted">{int(run.n_total)} customers, {(run.treated_share * 100).toFixed(0)}% treated, outcome rate {(run.outcome_rate * 100).toFixed(2)}%.</p>
      <section className="rounded-xl border border-line bg-panel p-4">
        <h2 className="font-semibold">Qini curves</h2>
        <p className="mb-2 text-sm text-muted">Sort customers by the model's score, then count the extra outcomes the treatment really caused among the top x%. Higher and earlier is better; the gray line is random targeting.</p>
        <QiniChart run={run} />
      </section>
      <section className="overflow-x-auto rounded-xl border border-line bg-panel p-4">
        <h2 className="mb-2 font-semibold">Results</h2>
        <table className="w-full text-sm tabular-nums">
          <thead className="text-left text-muted"><tr>
            <th className="py-1">Model</th><th>Qini</th><th>95% CI (split 0)</th><th>AUUC</th><th>Uplift in top 10% (pts)</th><th>Top 30% (pts)</th>{hasPehe && <th>PEHE (error vs truth)</th>}</tr></thead>
          <tbody>{models.map((m) => { const r = run.models[m]; return (
            <tr key={m} className="border-t border-line"><td className="py-1.5">{MODEL_LABELS[m]}</td>
              <td>{ms(r.qini)}</td><td>{r.qini.seed0_ci ? `[${fmt(r.qini.seed0_ci[0])}, ${fmt(r.qini.seed0_ci[1])}]` : '–'}</td>
              <td>{ms(r.auuc)}</td><td>{msPts(r.uplift_at_10)}</td><td>{msPts(r.uplift_at_30)}</td>
              {hasPehe && <td>{r.pehe ? fmt(r.pehe.mean, 4) : '–'}</td>}</tr>) })}</tbody>
        </table>
      </section>
      {run.paired && (
        <section className="rounded-xl border border-line bg-panel p-4">
          <h2 className="mb-2 font-semibold">Direct comparison with buy-likelihood targeting</h2>
          <p className="mb-2 text-sm text-muted">Both models scored on the same test customers and the same 200 bootstrap resamples, so the interval is for the difference itself.</p>
          <table className="w-full text-sm tabular-nums"><thead className="text-left text-muted"><tr><th className="py-1">Model</th><th>Metric</th><th>Model</th><th>Buy-likelihood</th><th>Difference [95% CI]</th></tr></thead>
            <tbody>{Object.entries(run.paired).flatMap(([k, v]) => ['qini', 'uplift_at_10', 'uplift_at_30'].map((met) => {
              const r = v[met], p = met !== 'qini', f = (x) => (p ? pts(x) : fmt(x))
              const sig = r.diff_ci_low > 0 ? 'better' : r.diff_ci_high < 0 ? 'worse' : 'no clear difference'
              return (<tr key={k + met} className="border-t border-line"><td className="py-1.5">{MODEL_LABELS[k.replace('_minus_response', '')]}</td>
                <td>{met === 'qini' ? 'Qini' : `Uplift in top ${met.slice(-2)}%`}</td><td>{f(r.a)}</td><td>{f(r.b)}</td>
                <td>{f(r.diff)} [{f(r.diff_ci_low)}, {f(r.diff_ci_high)}] <span className="text-muted">({sig})</span></td></tr>)
            }))}</tbody></table>
        </section>)}
      <section className="rounded-xl border border-line bg-panel p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">Decile check</h2>
          <select value={dec} onChange={(e) => setDec(e.target.value)} className="rounded border border-line px-2 py-1 text-sm">
            {models.map((m) => <option key={m} value={m}>{MODEL_LABELS[m]}</option>)}</select>
        </div>
        <p className="mb-2 text-sm text-muted">Customers split into 10 equal groups by score. A trustworthy uplift model's actual uplift falls from group 1 to 10 and lines up with its prediction. Buy-likelihood and random have no prediction of uplift.</p>
        <Deciles run={run} model={dec} />
      </section>
      {key === 'hillstrom_visit_seeds' || key === 'synthetic_seeds' ? (
        <section className="rounded-xl border border-line bg-panel p-4 text-sm">
          <h2 className="mb-2 font-semibold">Cross-check with scikit-uplift and CausalML (same split, same base learner)</h2>
          <table className="tabular-nums"><thead className="text-left text-muted"><tr><th className="pr-6">Model</th><th className="pr-6">Ours (Qini)</th><th>Library</th></tr></thead>
            <tbody>{Object.entries(data.crosscheck[key.replace('_seeds', '')] ?? {}).map(([m, v]) => (
              <tr key={m}><td className="pr-6">{MODEL_LABELS[m]}</td><td>{fmt(v.ours, 4)}</td><td>{fmt(v.scikit_uplift ?? v.causalml, 4)} <span className="text-muted">({v.causalml != null ? 'CausalML' : 'scikit-uplift'})</span></td></tr>))}</tbody></table>
          <p className="mt-2 text-muted">Class transformation differs on purpose: ours re-weights for unequal treated and control groups, scikit-uplift's assumes 50/50.</p>
        </section>) : null}
      <Note>Offline evaluation on randomized-trial data. Not a claim of business impact.</Note>
    </div>)
}
