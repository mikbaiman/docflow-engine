import type { Connection, Edge } from '@xyflow/react'
import { useCallback } from 'react'

import { isCompatible } from '@/lib/ports'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'

/** Port type of a handle on a node, looked up from the plugin manifest. */
export function getPortType(
  nodeId: string,
  handleId: string | null | undefined,
  kind: 'source' | 'target',
): string | undefined {
  const node = usePipelineStore.getState().nodes.find((n) => n.id === nodeId)
  const plugin = node && useCatalogStore.getState().plugins[node.data.pluginId]
  const ports = kind === 'source' ? plugin?.outputs : plugin?.inputs
  return ports?.find((p) => p.name === handleId)?.type
}

function createsCycle(source: string, target: string): boolean {
  const { edges } = usePipelineStore.getState()
  const stack = [target]
  const seen = new Set<string>()
  while (stack.length) {
    const current = stack.pop()!
    if (current === source) return true
    if (seen.has(current)) continue
    seen.add(current)
    edges.filter((e) => e.source === current).forEach((e) => stack.push(e.target))
  }
  return false
}

export function checkConnection(c: Connection | Edge): boolean {
  if (!c.source || !c.target || c.source === c.target) return false
  const out = getPortType(c.source, c.sourceHandle, 'source')
  const inp = getPortType(c.target, c.targetHandle, 'target')
  if (!out || !inp) return false
  if (!isCompatible(out, inp, useCatalogStore.getState().portTypes)) return false
  return !createsCycle(c.source, c.target)
}

/** Callbacks wiring the type rules into React Flow. */
export function useConnectionRules() {
  const connect = usePipelineStore((s) => s.connect)
  const isValidConnection = useCallback((c: Connection | Edge) => checkConnection(c), [])
  const onConnect = useCallback(
    (c: Connection) => {
      if (checkConnection(c)) connect(c, getPortType(c.source, c.sourceHandle, 'source'))
    },
    [connect],
  )
  return { isValidConnection, onConnect }
}
