import { useEffect, useState } from 'react'
import { api } from '../services/api'

export function useApiRequest(path, key = null) {
  const [attempt, setAttempt] = useState(0)
  const [response, setResponse] = useState(null)

  useEffect(() => {
    if (path === null) return
    const controller = new AbortController()
    api.get(path, { signal: controller.signal }).then(
      ({ data }) => {
        if (!controller.signal.aborted) setResponse({ path, key, attempt, data })
      },
      (error) => {
        if (!controller.signal.aborted) setResponse({ path, key, attempt, error })
      },
    )
    return () => controller.abort()
  }, [path, key, attempt])

  const current = response?.path === path && response?.key === key && response?.attempt === attempt ? response : null
  return { ...current, loading: path !== null && !current, retry: () => setAttempt((value) => value + 1) }
}
