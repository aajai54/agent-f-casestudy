import { describe, expect, it } from 'vitest'
import { defaultRange } from './dates'
import { formatDate, formatMoney, formatMonth, formatStatus, toChartNumber } from './format'

describe('defaultRange', () => {
  it.each([
    [new Date(2026, 10, 30), '2026-05-30', '2026-11-30'],
    [new Date(2026, 7, 31), '2026-02-28', '2026-08-31'],
    [new Date(2028, 7, 31), '2028-02-29', '2028-08-31'],
    [new Date(2026, 1, 15, 0, 30), '2025-08-15', '2026-02-15'],
  ])('goes back six months from %s', (today, from, to) => {
    expect(defaultRange(today)).toEqual({ from, to })
  })
})

describe('format', () => {
  it('formats money exactly', () => {
    expect(formatMoney('1234.50')).toBe('€1,234.50')
    expect(formatMoney(-5)).toBe('-€5.00')
    expect(formatMoney('0.00')).toBe('€0.00')
  })

  it('never turns a missing amount into zero', () => {
    expect(formatMoney(null)).toBe('Not available')
    expect(toChartNumber(null)).toBeNull()
  })

  it('formats dates and statuses', () => {
    expect(formatDate('2026-11-30')).toBe('30 Nov 2026')
    expect(formatDate('invalid')).toBe('Not available')
    expect(formatMonth('2026-01')).toBe('Jan 26')
    expect(formatStatus('COMPLETED_WITH_ERRORS')).toBe('Completed with errors')
  })
})
