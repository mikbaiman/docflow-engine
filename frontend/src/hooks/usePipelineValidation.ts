import { useEffect, useMemo } from 'react'

import { toPipelineSpec } from '@/lib/pipeline'
import { api } from '@/services/api'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'

/** Re-validates the graph on the backend (debounced) whenever its structure or config changes. */
export function usePipelineValidation(delayMs = 350) {
  const ready = useCatalogStore((s) => s.status === 'ready')
  const nodes = usePipelineStore((s) => s.nodes)
  const edges = usePipelineStore((s) => s.edges)
  const setIssues = usePipelineStore((s) => s.setIssues)

  // Ignore pure layout changes (dragging nodes) - only plugins, configs and wiring matter.
  const structureKey = useMemo(() => {
    const spec = toPipelineSpec(nodes, edges)
    return JSON.stringify({
      nodes: spec.nodes.map(({ ui: _ui, ...n }) => n),
      edges: spec.edges,
    })
  }, [nodes, edges])

  useEffect(() => {
    if (!ready) return
    const controller = new AbortController()
    const timer = setTimeout(async () => {
      const { nodes: n, edges: e } = usePipelineStore.getState()
      if (!n.length) return setIssues([])
      try {
        const result = await api.validatePipeline(toPipelineSpec(n, e), controller.signal)
        setIssues(result.issues)
      } catch {
        /* network errors surface elsewhere */
      }
    }, delayMs)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [structureKey, ready, delayMs, setIssues])
}
