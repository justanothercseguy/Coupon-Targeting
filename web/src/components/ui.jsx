export function Stat({ label, value, sub }) {
  return (
    <div className="rounded-lg border border-line bg-panel px-4 py-3">
      <div className="text-xs text-muted">{label}</div>
      <div className="text-xl font-semibold tabular-nums">{value}</div>
      {sub && <div className="text-xs text-muted">{sub}</div>}
    </div>
  )
}
export function Note({ children }) {
  return <p className="rounded-md border-l-2 border-accent bg-accent-soft/60 px-3 py-2 text-sm text-ink">{children}</p>
}
export function Loading({ error }) {
  return <p className="text-sm text-muted">{error ? `Could not load data: ${error.message}` : 'Loading…'}</p>
}
export function H1({ children, sub }) {
  return (<div className="mb-6"><h1 className="text-2xl font-semibold">{children}</h1>
    {sub && <p className="mt-1 max-w-3xl text-muted">{sub}</p>}</div>)
}
export function Swatch({ color, ring }) {
  return <span className="inline-block h-3 w-3 rounded-full align-middle"
    style={{ background: color, boxShadow: ring ? `inset 0 0 0 1.5px ${ring}` : undefined }} />
}
