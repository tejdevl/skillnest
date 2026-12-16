import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react'

function useVisiblePolling(scope, load) {
  const loadLatest = useEffectEvent(load)
  const trigger = useRef(null)
  const refresh = useCallback(() => trigger.current?.(), [])

  useEffect(() => {
    if (scope == null) return
    let stopped = false
    let pending = false
    let queued = false
    let timer
    let controller

    async function run() {
      clearTimeout(timer)
      if (stopped || document.hidden) return
      if (pending) {
        queued = true
        return
      }
      pending = true
      controller = new AbortController()
      try {
        await loadLatest(controller.signal)
      } finally {
        pending = false
        if (!stopped && !document.hidden) {
          timer = setTimeout(run, queued ? 0 : 5000)
          queued = false
        }
      }
    }

    function visibilityChanged() {
      if (document.hidden) {
        clearTimeout(timer)
        controller?.abort()
      } else {
        run()
      }
    }

    trigger.current = run
    document.addEventListener('visibilitychange', visibilityChanged)
    run()
    return () => {
      stopped = true
      clearTimeout(timer)
      controller?.abort()
      trigger.current = null
      document.removeEventListener('visibilitychange', visibilityChanged)
    }
  }, [scope])

  return refresh
}

export function usePolledRequest(scope, load, onResult) {
  const [response, setResponse] = useState(null)
  const refresh = useVisiblePolling(scope, async (signal) => {
    try {
      const data = await load(signal)
      if (signal.aborted) return
      setResponse({ scope, data })
      await onResult?.(data, signal)
    } catch (error) {
      if (signal.aborted) return
      const denied = [401, 403, 404].includes(error.response?.status)
      setResponse((previous) => ({ scope, error, data: !denied && previous?.scope === scope ? previous.data : undefined }))
    }
  })
  const current = response?.scope === scope ? response : null
  return { ...current, loading: scope != null && !current, refresh }
}
