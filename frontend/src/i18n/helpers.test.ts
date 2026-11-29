import { describe, expect, it } from 'vitest'
import { formatPeriod, formatShortDate } from './helpers'

describe('human-readable date labels', () => {
  it('shows billing periods as month names while keeping unknown values intact', () => {
    expect(formatPeriod('2026-08')).toBe('August 2026')
    expect(formatPeriod('not-a-month')).toBe('not-a-month')
  })

  it('formats date-only values without a time or timezone shift', () => {
    expect(formatShortDate('2026-08-02')).toBe('2 Aug 2026')
    expect(formatShortDate('unknown')).toBe('unknown')
  })
})
