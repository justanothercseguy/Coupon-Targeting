// Pure helpers for the campaign plan (unit-tested in plan.test.js).

// The selected shop's currency symbol (a shop setting; empty = no symbol).
let currency = ''
export function setCurrency(symbol) { currency = symbol || '' }

/** Money with a sign and 2 decimals, e.g. +93.30 or −₹828.59. */
export function money(x, sign = false) {
  if (x == null || Number.isNaN(x)) return '–'
  const s = Math.abs(x).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return `${x < 0 ? '−' : sign ? '+' : ''}${currency}${s}`
}

/** Rows (array of objects) -> CSV text, quoting fields that need it. */
export function toCSV(rows) {
  if (!rows.length) return ''
  const cols = Object.keys(rows[0])
  const cell = (v) => {
    const s = v == null ? '' : String(v)
    return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s
  }
  return [cols.join(','), ...rows.map((r) => cols.map((c) => cell(r[c])).join(','))].join('\n')
}

/** One sentence a shop owner can act on. */
export function headline(plan) {
  const p = plan.plan
  if (!p.customers) return `Don't send any discounts: for none of these ${plan.n.toLocaleString('en-US')} customers is a discount expected to pay for itself.`
  return `Send a discount to ${p.customers.toLocaleString('en-US')} of ${plan.n.toLocaleString('en-US')} customers: about `
    + `${p.extra_purchases.toFixed(0)} extra orders for ${money(p.discount_cost)} in discounts, an expected profit of ${money(p.expected_profit, true)}.`
}
