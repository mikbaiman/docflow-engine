import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  Panel,
  ReactFlow,
  useReactFlow,
  type OnSelectionChangeParams,
} from '@xyflow/react'
import { MousePointerClick } from 'lucide-react'
import { useCallback, useMemo, type DragEvent } from 'react'

import { getPortType, useConnectionRules } from '@/hooks/useConnectionRules'
import { portColor } from '@/lib/ports'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'
import { useRunStore } from '@/store/runStore'
import type { PipelineEdge, ProcessorNode } from '@/types/pipeline'

import { nodeTypes } from './nodeTypes'

export const PLUGIN_DRAG_MIME = 'application/docflow-plugin'

export function PipelineCanvas() {
  const nodes = usePipelineStore((s) => s.nodes)
  const edges = usePipelineStore((s) => s.edges)
  const onNodesChange = usePipelineStore((s) => s.onNodesChange)
  const onEdgesChange = usePipelineStore((s) => s.onEdgesChange)
  const addNode = usePipelineStore((s) => s.addNode)
  const setSelectedId = usePipelineStore((s) => s.setSelectedId)
  const portTypes = useCatalogStore((s) => s.portTypes)
  const nodeSummary = useRunStore((s) => s.run?.node_summary)
  const { isValidConnection, onConnect } = useConnectionRules()
  const { screenToFlowPosition } = useReactFlow()

  // Colour each wire by the type flowing through it; animate wires feeding running nodes.
  const styledEdges = useMemo<PipelineEdge[]>(
    () =>
      edges.map((e) => {
        const type = e.data?.portType ?? getPortType(e.source, e.sourceHandle, 'source') ?? ''
        const color = portColor(type, portTypes)
        return {
          ...e,
          animated: nodeSummary?.[e.target]?.status === 'running',
          style: { stroke: color, ...e.style },
        }
      }),
    [edges, portTypes, nodeSummary],
  )

  const onDragOver = useCallback((event: DragEvent) => {
    event.preventDefault()
    event.dataTransfer.dropEffect = 'move'
  }, [])

  const onDrop = useCallback(
    (event: DragEvent) => {
      event.preventDefault()
      const pluginId = event.dataTransfer.getData(PLUGIN_DRAG_MIME)
      if (!pluginId) return
      const pos = screenToFlowPosition({ x: event.clientX - 120, y: event.clientY - 24 })
      addNode(pluginId, pos)
    },
    [addNode, screenToFlowPosition],
  )

  const onSelectionChange = useCallback(
    ({ nodes: selected }: OnSelectionChangeParams<ProcessorNode, PipelineEdge>) =>
      setSelectedId(selected.length === 1 ? (selected[0]?.id ?? null) : null),
    [setSelectedId],
  )

  return (
    <div className="relative h-full w-full" onDragOver={onDragOver} onDrop={onDrop}>
      <ReactFlow<ProcessorNode, PipelineEdge>
        nodes={nodes}
        edges={styledEdges}
        nodeTypes={nodeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        isValidConnection={isValidConnection}
        onSelectionChange={onSelectionChange}
        deleteKeyCode={['Backspace', 'Delete']}
        defaultEdgeOptions={{ type: 'default' }}
        connectionRadius={28}
        snapToGrid
        snapGrid={[10, 10]}
        fitView
        fitViewOptions={{ padding: 0.25, maxZoom: 1.1 }}
        minZoom={0.2}
        maxZoom={2}
      >
        <Background variant={BackgroundVariant.Dots} gap={18} size={1.3} color="#d4d4d8" />
        <Controls showInteractive={false} position="bottom-left" />
        <MiniMap
          position="bottom-right"
          pannable
          zoomable
          style={{ width: 160, height: 110 }}
          nodeBorderRadius={8}
          nodeColor="#e4e4e7"
          maskColor="rgb(247 247 248 / 0.7)"
        />
        {nodes.length === 0 && (
          <Panel position="top-center" className="pointer-events-none mt-[30vh]">
            <div className="flex flex-col items-center gap-2 text-center text-zinc-400">
              <MousePointerClick className="size-6" strokeWidth={1.5} />
              <p className="text-sm font-medium text-zinc-500">Your canvas is empty</p>
              <p className="text-xs">Drag a node from the palette, or click one to add it.</p>
            </div>
          </Panel>
        )}
      </ReactFlow>
    </div>
  )
}
