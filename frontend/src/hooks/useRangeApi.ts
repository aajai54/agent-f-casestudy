import { useCallback } from 'react'
import type { DateRange } from '../types/api'
import { useApi } from './useApi'

/** `load` must be a stable function, such as one from services/api. */
export function useRangeApi<T>(
  load: (range: DateRange, signal: AbortSignal) => Promise<T>,
  { from, to }: DateRange,
) {
  return useApi(
    useCallback((signal: AbortSignal) => load({ from, to }, signal), [load, from, to]),
  )
}
