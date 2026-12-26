import { NavLink, Outlet } from 'react-router-dom'
import { resetShops, setSelectedShop, useCurrentShop } from '../lib/shops.js'
import { signOut, useAuth, useSite } from '../lib/api.js'
import { BarChart3, BookOpen, ClipboardCheck, ClipboardList, LayoutDashboard, LogOut, Store, Ticket, UserCheck } from 'lucide-react'

// Side menu: what a shop uses (dashboard, plan, one-customer check, shops), then a short explainer.
const GROUPS = [
  [null, [['/', 'Dashboard', LayoutDashboard], ['/plan', 'Plan a campaign', ClipboardList],
          ['/results', 'Results', ClipboardCheck], ['/new-customer', 'Check one customer', UserCheck], ['/shops', 'Shops', Store]]],
  ['Learn', [['/how-it-works', 'How it works', BookOpen]]],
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

// Which shop's model and settings the scoring page uses. Hidden if the API is down.
function ShopSwitcher() {
  const { shops, shop } = useCurrentShop()
  if (!shops?.length) return null
  return (
    <label className="mx-6 mb-4 block text-xs text-muted">Shop
      <select value={shop?.id ?? ''} onChange={(e) => setSelectedShop(e.target.value)}
        className="mt-1 w-full rounded-lg border border-line bg-panel2 px-2 py-1.5 text-sm text-ink outline-none focus:border-accent">
        {shops.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
      </select>
    </label>)
}

function Account() {
  const auth = useAuth()
  return (
    <div className="mx-6 mb-4 flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm">
      <span className="truncate text-muted">Signed in as <span className="text-ink">{auth?.name}</span></span>
      <button type="button" onClick={() => { resetShops(); signOut() }} title="Sign out" aria-label="Sign out"
        className="text-muted hover:text-ink"><LogOut size={16} aria-hidden="true" /></button>
    </div>)
}

export default function Layout() {
  const { site } = useSite()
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
        <ShopSwitcher />
        <nav className="pb-6">
          {GROUPS.map(([title, items]) => (
            <div key={title ?? 'main'} className="mb-3">
              {title && <div className="px-6 pb-1 pt-3 text-[11px] font-medium uppercase tracking-wider text-muted/70">{title}</div>}
              {items.map(([to, label, Icon]) => <Item key={to} to={to} label={label} Icon={Icon} />)}
            </div>))}
        </nav>
        <Account />
        <div className="hidden px-6 pb-6 text-[11px] leading-relaxed text-muted/70 md:block">
          <BarChart3 size={14} className="mb-1" aria-hidden="true" />
          Money figures are estimates from each shop's model and settings. The demo store is simulated.
        </div>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-5 py-8 md:px-10"><div className="mx-auto max-w-6xl">
        {site?.notice && <p className="mb-6 rounded-lg border-l-2 border-accent bg-accent-soft/60 px-3 py-2 text-sm">{site.notice}</p>}
        <Outlet /></div></main>
    </div>
  )
}
