import {
  addEdge,
  type Connection,
  type OnEdgesChange,
  type OnNodesChange,
  type XYPosition,
} from '@xyflow/react'
import { create } from 'zustand'
import { persist } from 'zustand/middleware'

import { fromPipelineSpec, newNodeId } from '@/lib/pipeline'
import type {
  PipelineEdge,
  PipelineSpec,
  ProcessorNode,
  ValidationIssue,
} from '@/types/pipeline'

interface PipelineState {
  name: string
  nodes: ProcessorNode[]
  edges: PipelineEdge[]
  selectedNodeId: string | null
  issues: ValidationIssue[]
  /** True once the user (or the example loader) has put something on the canvas. */
  initialized: boolean

  onNodesChange: OnNodesChange<ProcessorNode>
  onEdgesChange: OnEdgesChange<PipelineEdge>
  connect: (connection: Connection, portType: string | undefined) => void
  addNode: (pluginId: string, position: XYPosition) => string
  removeNode: (nodeId: string) => void
  setConfigValue: (nodeId: string, key: string, value: unknown) => void
  resetConfig: (nodeId: string, key?: string) => void
  select: (nodeId: string | null) => void
  setSelectedId: (nodeId: string | null) => void
  setName: (name: string) => void
  setIssues: (issues: ValidationIssue[]) => void
  loadSpec: (spec: PipelineSpec) => void
  clear: () => void
}

const updateNode = (
  nodes: ProcessorNode[],
  nodeId: string,
  fn: (node: ProcessorNode) => ProcessorNode,
) => nodes.map((n) => (n.id === nodeId ? fn(n) : n))

export const usePipelineStore = create<PipelineState>()(
  persist(
    (set, get) => ({
      name: 'Untitled pipeline',
      nodes: [],
      edges: [],
      selectedNodeId: null,
      issues: [],
      initialized: false,

      onNodesChange: (changes) => {
        const nodes = changes.applyTo(get().nodes)
        const ids = new Set(nodes.map((n) => n.id))
        set({
          nodes,
          selectedNodeId: ids.has(get().selectedNodeId ?? '') ? get().selectedNodeId : null,
        })
      },
      onEdgesChange: (changes) => set({ edges: changes.applyTo(get().edges) }),

      connect: (connection, portType) => {
        // An input accepts a single connection: a new wire replaces the old one.
        const edges = get().edges.filter(
          (e) => !(e.target === connection.target && e.targetHandle === connection.targetHandle),
        )
        const edge: PipelineEdge = {
          ...connection,
          id: `e:${connection.source}.${connection.sourceHandle}->${connection.target}.${connection.targetHandle}`,
          data: { portType },
        }
        set({ edges: addEdge(edge, edges) })
      },

      addNode: (pluginId, position) => {
        const id = newNodeId(pluginId)
        const node: ProcessorNode = {
          id,
          type: 'processor',
          position,
          data: { pluginId, config: {} },
        }
        set({
          nodes: [...get().nodes.map((n) => ({ ...n, selected: false })), { ...node, selected: true }],
          selectedNodeId: id,
          initialized: true,
        })
        return id
      },

      removeNode: (nodeId) =>
        set({
          nodes: get().nodes.filter((n) => n.id !== nodeId),
          edges: get().edges.filter((e) => e.source !== nodeId && e.target !== nodeId),
          selectedNodeId: get().selectedNodeId === nodeId ? null : get().selectedNodeId,
        }),

      setConfigValue: (nodeId, key, value) =>
        set({
          nodes: updateNode(get().nodes, nodeId, (n) => ({
            ...n,
            data: { ...n.data, config: { ...n.data.config, [key]: value } },
          })),
        }),

      resetConfig: (nodeId, key) =>
        set({
          nodes: updateNode(get().nodes, nodeId, (n) => {
            if (key === undefined) return { ...n, data: { ...n.data, config: {} } }
            const { [key]: _removed, ...rest } = n.data.config
            return { ...n, data: { ...n.data, config: rest } }
          }),
        }),

      select: (nodeId) =>
        set({
          selectedNodeId: nodeId,
          nodes: get().nodes.map((n) =>
            n.selected === (n.id === nodeId) ? n : { ...n, selected: n.id === nodeId },
          ),
        }),
      setSelectedId: (selectedNodeId) => set({ selectedNodeId }),
      setName: (name) => set({ name }),
      setIssues: (issues) => set({ issues }),
      loadSpec: (spec) => {
        const { nodes, edges } = fromPipelineSpec(spec)
        set({ name: spec.name, nodes, edges, selectedNodeId: null, issues: [], initialized: true })
      },
      clear: () => set({ nodes: [], edges: [], selectedNodeId: null, issues: [], initialized: true }),
    }),
    {
      name: 'docflow.pipeline.v1',
      partialize: (s) => ({ name: s.name, nodes: s.nodes, edges: s.edges, initialized: s.initialized }),
    },
  ),
)
