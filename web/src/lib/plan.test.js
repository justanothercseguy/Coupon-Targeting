import { describe, expect, it } from 'vitest'
import { headline, money, toCSV } from './plan.js'

describe('plan helpers', () => {
  it('formats money with a real minus sign', () => {
    expect(money(93.296)).toBe('93.30')
    expect(money(-828.59)).toBe('−828.59')
    expect(money(5, true)).toBe('+5.00')
    expect(money(null)).toBe('–')
  })
  it('writes CSV and quotes awkward fields', () => {
    expect(toCSV([{ a: 1, b: 'x, y' }, { a: 2, b: 'say "hi"' }])).toBe('a,b\n1,"x, y"\n2,"say ""hi"""')
    expect(toCSV([])).toBe('')
  })
  it('says plainly when no discount pays for itself', () => {
    const none = { n: 10, plan: { customers: 0 } }
    expect(headline(none)).toMatch(/^Don't send any discounts/)
    const some = { n: 2000, plan: { customers: 231, extra_purchases: 14.6, discount_cost: 161.08, expected_profit: 93.3 } }
    expect(headline(some)).toBe('Send a discount to 231 of 2,000 customers: about 15 extra orders for 161.08 in discounts, an expected profit of +93.30.')
  })
})
