import { useEffect } from 'react'

import { api } from '@/services/api'
import { isActive, useRunStore } from '@/store/runStore'

const INTERVAL_MS = 600

/** Polls the active run until it reaches a terminal state. */
export function useRunPolling() {
  const runId = useRunStore((s) => s.run?.id)
  const active = useRunStore((s) => isActive(s.run))

  useEffect(() => {
    if (!runId || !active) return
    let cancelled = false
    let timer: ReturnType<typeof setTimeout>

    const tick = async () => {
      try {
        const run = await api.getRun(runId)
        if (cancelled) return
        useRunStore.getState().setRun(run)
        if (isActive(run)) timer = setTimeout(tick, INTERVAL_MS)
      } catch {
        if (!cancelled) timer = setTimeout(tick, INTERVAL_MS * 3)
      }
    }
    timer = setTimeout(tick, INTERVAL_MS / 2)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [runId, active])
}
