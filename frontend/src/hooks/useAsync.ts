import { useCallback, useEffect, useRef, useState } from 'react'

export function useAsync<T>(loader: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const loaderRef = useRef(loader)
  const latestRequest = useRef(0)
  const mounted = useRef(false)
  loaderRef.current = loader

  const run = useCallback(async () => {
    const requestId = ++latestRequest.current
    if (mounted.current) setLoading(true)
    try {
      const result = await loaderRef.current()
      if (mounted.current && requestId === latestRequest.current) {
        setData(result)
        setError(null)
      }
      return result
    } catch (err) {
      if (mounted.current && requestId === latestRequest.current) {
        setError(err instanceof Error ? err.message : 'Request failed')
      }
      throw err
    } finally {
      if (mounted.current && requestId === latestRequest.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    mounted.current = true
    run().catch(() => undefined)
    return () => {
      mounted.current = false
      latestRequest.current += 1
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  return { data, error, loading, reload: run }
}
