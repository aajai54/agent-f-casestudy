import type { Money } from '../types/api'

export const NOT_AVAILABLE = 'Not available'

const money = new Intl.NumberFormat('en-IE', { style: 'currency', currency: 'EUR' })
const compactMoney = new Intl.NumberFormat('en-IE', {
  style: 'currency',
  currency: 'EUR',
  notation: 'compact',
  maximumFractionDigits: 1,
})
const amount = new Intl.NumberFormat('en-IE', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 8,
})
const integer = new Intl.NumberFormat('en-IE')
const day = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' })
const timestamp = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'short',
})
const month = new Intl.DateTimeFormat('en-GB', {
  month: 'short',
  year: '2-digit',
  timeZone: 'UTC',
})

/** Intl formats decimal strings exactly, so they are not converted to numbers. */
export function formatMoney(value: Money | null | undefined): string {
  return value == null ? NOT_AVAILABLE : money.format(value as number)
}

/** Without currency, for tables that have a currency column. */
export function formatAmount(value: string): string {
  return amount.format(value as unknown as number)
}

export function formatCompactMoney(value: Money | null | undefined): string {
  return value == null ? NOT_AVAILABLE : compactMoney.format(value as number)
}

export function formatCount(value: number | null | undefined): string {
  return value == null ? NOT_AVAILABLE : integer.format(value)
}

function formatWith(format: Intl.DateTimeFormat, value: string | null | undefined) {
  const date = value ? new Date(value) : null
  return date && !Number.isNaN(date.getTime()) ? format.format(date) : NOT_AVAILABLE
}

/** YYYY-MM-DD */
export const formatDate = (value: string | null | undefined) => formatWith(day, value)

/** ISO timestamp, shown in the local time zone */
export const formatTimestamp = (value: string | null | undefined) =>
  formatWith(timestamp, value)

/** YYYY-MM */
export const formatMonth = (value: string) => formatWith(month, `${value}-01`)

/** partially_completed and COMPLETED_WITH_ERRORS to readable text */
export function formatStatus(value: string): string {
  const text = value.replaceAll('_', ' ').toLowerCase()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** For bar lengths only. A missing amount stays missing instead of becoming zero. */
export function toChartNumber(value: Money | null): number | null {
  return value == null ? null : Number(value)
}
