// "Beat the model" logic (pure functions, unit-tested in game.test.js).
// Real Hillstrom customers: t = got the email (randomized), y = visited.

/** Real uplift of a group = visit rate of emailed customers - visit rate of the rest.
 *  Randomization makes this an honest estimate. 95% CI by the normal approximation. */
export function groupUplift(idx, t, y) {
  let nt = 0, nc = 0, yt = 0, yc = 0
  for (const i of idx) {
    if (t[i] === 1) { nt++; yt += y[i] } else { nc++; yc += y[i] }
  }
  if (nt === 0 || nc === 0) return { n: idx.length, nt, nc, uplift: null, lo: null, hi: null }
  const pt = yt / nt, pc = yc / nc
  const se = Math.sqrt((pt * (1 - pt)) / nt + (pc * (1 - pc)) / nc)
  const u = pt - pc
  return { n: idx.length, nt, nc, rateT: pt, rateC: pc, uplift: u, lo: u - 1.96 * se, hi: u + 1.96 * se }
}

export function applyFilters(cols, f) {
  const out = []
  for (let i = 0; i < cols.t.length; i++) {
    if (f.channels.length && !f.channels.includes(cols.channel[i])) continue
    if (f.zips.length && !f.zips.includes(cols.zip_code[i])) continue
    if (f.newbie !== 'any' && cols.newbie[i] !== Number(f.newbie)) continue
    if (f.womens !== 'any' && cols.womens[i] !== Number(f.womens)) continue
    if (f.mens !== 'any' && cols.mens[i] !== Number(f.mens)) continue
    if (cols.recency[i] < f.recency[0] || cols.recency[i] > f.recency[1]) continue
    if (cols.history[i] < f.minHistory) continue
    out.push(i)
  }
  return out
}

/** The model's pick of the same size: the n customers with the highest predicted uplift. */
export function modelPick(score, n) {
  return score.map((s, i) => [s, i]).sort((a, b) => b[0] - a[0]).slice(0, n).map((p) => p[1])
}
