import { NavLink, Outlet } from 'react-router-dom'
import { BarChart3, Boxes, FileText, FlaskConical, Gamepad2, LayoutDashboard, PlayCircle, Ticket, UserPlus, Users } from 'lucide-react'

// Side menu: the dashboard and the live form first (what a marketing team would use),
// then the pages that explain and prove the method.
const GROUPS = [
  [null, [['/', 'Dashboard', LayoutDashboard], ['/new-customer', 'Score new customer', UserPlus],
          ['/score', 'Score test customers', Users]]],
  ['Explain', [['/replay', 'Campaign replay', PlayCircle], ['/beat-the-model', 'Beat the model', Gamepad2]]],
  ['Evidence', [['/proof', 'Proof', FlaskConical], ['/built', "How it's built", Boxes], ['/report', 'Report', FileText]]],
]

function Item({ to, label, Icon }) {
  return (
    <NavLink to={to} end
      className={({ isActive }) => `relative flex items-center gap-3 px-6 py-2.5 text-sm transition-colors ${isActive
        ? 'bg-accent-soft font-medium text-ink after:absolute after:inset-y-0 after:right-0 after:w-1 after:bg-accent'
        : 'text-muted hover:bg-panel2 hover:text-ink'}`}>
      <Icon size={17} strokeWidth={1.8} aria-hidden="true" />{label}
    </NavLink>)
}

export default function Layout() {
  return (
    <div className="min-h-screen md:flex">
      <aside className="shrink-0 border-line bg-side md:w-64 md:border-r">
        <div className="md:sticky md:top-0 md:max-h-screen md:overflow-y-auto">
        <div className="flex items-center gap-2.5 px-6 py-6">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-accent-ink">
            <Ticket size={18} strokeWidth={2.2} aria-hidden="true" />
          </span>
          <div className="leading-tight"><div className="font-semibold">Coupon Uplift</div>
            <div className="text-xs text-muted">causal ML targeting</div></div>
        </div>
        <nav className="pb-6">
          {GROUPS.map(([title, items]) => (
            <div key={title ?? 'main'} className="mb-3">
              {title && <div className="px-6 pb-1 pt-3 text-[11px] font-medium uppercase tracking-wider text-muted/70">{title}</div>}
              {items.map(([to, label, Icon]) => <Item key={to} to={to} label={label} Icon={Icon} />)}
            </div>))}
        </nav>
        <div className="hidden px-6 pb-6 text-[11px] leading-relaxed text-muted/70 md:block">
          <BarChart3 size={14} className="mb-1" aria-hidden="true" />
          Offline evaluation on randomized-trial data (Criteo, Hillstrom) and synthetic data.
          Money figures are simulated. Not a claim of real business impact.
        </div>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-5 py-8 md:px-10"><div className="mx-auto max-w-6xl"><Outlet /></div></main>
    </div>
  )
}
