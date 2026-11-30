import { DEFAULT_RANGE_MONTHS } from '../config/app'
import type { DateRange } from '../types/api'

/** Local calendar date; toISOString would use the UTC day. */
export function toIsoDate(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

export function defaultRange(today = new Date()): DateRange {
  const year = today.getFullYear()
  const month = today.getMonth() - DEFAULT_RANGE_MONTHS
  // Day 0 of the next month: 31 August goes back to the last day of February.
  const lastDay = new Date(year, month + 1, 0).getDate()
  const from = new Date(year, month, Math.min(today.getDate(), lastDay))
  return { from: toIsoDate(from), to: toIsoDate(today) }
}

/** Date inputs report a half-typed year as 0002, so early years count as incomplete. */
export function rangeError({ from, to }: DateRange): string | undefined {
  if (from < '1900' || to < '1900') return 'Enter both dates.'
  if (from > to) return 'From must not be after To.'
  return undefined
}

/** Like rangeError, but either date may be empty. */
export function optionalRangeError({ from, to }: DateRange): string | undefined {
  if ((from && from < '1900') || (to && to < '1900')) return 'Enter a complete date.'
  if (from && to && from > to) return 'From must not be after To.'
  return undefined
}
