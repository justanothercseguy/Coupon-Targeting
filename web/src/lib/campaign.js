// Campaign replay logic (pure functions, unit-tested in campaign.test.js).
// Each dot is a synthetic customer whose behaviour with (y1) and without (y0) a coupon
// is KNOWN. A strategy targets the customers it ranks best (rank 0 = best).

export function groupOf(y0, y1) {
  if (y0 === 0 && y1 === 1) return 'persuadable'
  if (y0 === 1 && y1 === 1) return 'sure_thing'
  if (y0 === 1 && y1 === 0) return 'sleeping_dog'
  return 'lost_cause'
}

/** Indices of dots targeted after `step` of `budget` coupons were sent, best-ranked first. */
export function targetedSet(ranks, budget, step = budget) {
  const n = Math.min(step, budget)
  const s = new Set()
  ranks.forEach((r, i) => { if (r < n) s.add(i) })
  return s
}

/** Counters for a targeted set: what really happens, because y0 and y1 are known. */
export function campaignResult(dots, targeted, a) {
  let redeemed = 0, extra = 0, wasted = 0, hurt = 0, persuaded = 0
  for (const i of targeted) {
    const y0 = dots.y0[i], y1 = dots.y1[i]
    redeemed += y1                 // everyone who buys with a coupon uses it
    extra += y1 - y0               // orders that happen only because of the coupon
    if (y0 === 1 && y1 === 1) wasted += 1
    if (y0 === 1 && y1 === 0) hurt += 1
    if (y0 === 0 && y1 === 1) persuaded += 1
  }
  const spend = targeted.size * a.contact_cost + redeemed * a.coupon_value
  return { sent: targeted.size, redeemed, extra, wasted, hurt, persuaded, spend,
           profit: extra * a.margin_per_order - spend }
}
