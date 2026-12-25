import { describe, expect, it } from 'vitest'
import { applyFilters, groupUplift, modelPick } from './game.js'

describe('beat the model', () => {
  it('real uplift = treated rate - control rate', () => {
    const t = [1, 1, 0, 0], y = [1, 0, 0, 0]
    const r = groupUplift([0, 1, 2, 3], t, y)
    expect(r.uplift).toBeCloseTo(0.5)
    expect(r.lo).toBeLessThan(0.5)
    expect(groupUplift([0, 1], t, y).uplift).toBeNull()
  })
  it('model pick = top n by score', () => {
    expect(modelPick([0.1, 0.5, -0.2, 0.3], 2)).toEqual([1, 3])
  })
  it('filters combine with AND', () => {
    const cols = { t: [0, 1, 1], channel: ['Web', 'Phone', 'Web'], zip_code: ['Urban', 'Urban', 'Rural'], newbie: [1, 0, 1],
      womens: [1, 1, 0], mens: [0, 0, 1], recency: [2, 5, 11], history: [100, 50, 300] }
    const base = { channels: [], zips: [], newbie: 'any', womens: 'any', mens: 'any', recency: [1, 12], minHistory: 0 }
    expect(applyFilters(cols, base)).toEqual([0, 1, 2])
    expect(applyFilters(cols, { ...base, channels: ['Web'], newbie: '1' })).toEqual([0, 2])
    expect(applyFilters(cols, { ...base, recency: [1, 6], minHistory: 80 })).toEqual([0])
  })
})
