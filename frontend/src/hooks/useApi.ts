import { useCallback, useEffect, useState } from 'react'

export interface ApiState<T> {
  /** Kept from the previous request while a new one is loading. */
  data: T | undefined
  error: string | undefined
  loading: boolean
  reload: () => void
}

type Loader<T> = (signal: AbortSignal) => Promise<T>

interface Settled<T> {
  load: Loader<T>
  attempt: number
  data?: T
  error?: string
}

/** Runs `load` on mount, on reload and when it changes. Memoize it with useCallback. */
export function useApi<T>(load: Loader<T>): ApiState<T> {
  const [attempt, setAttempt] = useState(0)
  const [settled, setSettled] = useState<Settled<T>>()

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setSettled({ load, attempt, data })
      },
      (reason: unknown) => {
        if (controller.signal.aborted) return
        const error = reason instanceof Error ? reason.message : 'Request failed.'
        setSettled({ load, attempt, error })
      },
    )
    return () => controller.abort()
  }, [load, attempt])

  const reload = useCallback(() => setAttempt((value) => value + 1), [])
  const loading = settled?.load !== load || settled.attempt !== attempt

  return {
    data: settled?.data,
    error: loading ? undefined : settled.error,
    loading,
    reload,
  }
}
