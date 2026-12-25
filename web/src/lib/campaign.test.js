import { describe, expect, it } from 'vitest'
import { campaignResult, groupOf, targetedSet } from './campaign.js'

const dots = { y0: [0, 1, 1, 0], y1: [1, 1, 0, 0] } // persuadable, sure thing, sleeping dog, lost cause
const a = { margin_per_order: 30, coupon_value: 5, contact_cost: 0.1 }

describe('campaign replay', () => {
  it('labels the four groups', () => {
    expect([0, 1, 2, 3].map((i) => groupOf(dots.y0[i], dots.y1[i]))).toEqual(['persuadable', 'sure_thing', 'sleeping_dog', 'lost_cause'])
  })
  it('targets best ranks first and respects the budget', () => {
    expect([...targetedSet([3, 0, 1, 2], 2)].sort()).toEqual([1, 2])
    expect(targetedSet([3, 0, 1, 2], 2, 1).size).toBe(1)
    expect(targetedSet([3, 0, 1, 2], 2, 10).size).toBe(2)
  })
  it('counts what really happens', () => {
    const r = campaignResult(dots, new Set([0, 1, 2, 3]), a)
    expect(r).toMatchObject({ sent: 4, redeemed: 2, extra: 0, wasted: 1, hurt: 1, persuaded: 1 })
    expect(r.spend).toBeCloseTo(4 * 0.1 + 2 * 5)
    expect(r.profit).toBeCloseTo(-r.spend)
    expect(campaignResult(dots, new Set([0]), a).profit).toBeCloseTo(30 - 5 - 0.1)
  })
})
