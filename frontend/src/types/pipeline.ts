/** Mirrors `docflow/schemas/pipeline.py`, plus React Flow node/edge typings. */
import type { Edge, Node } from '@xyflow/react'

export type ConfigValues = Record<string, unknown>

export interface NodeSpec {
  id: string
  plugin: string
  config: ConfigValues
  ui?: Record<string, unknown>
}

export interface EdgeSpec {
  source: string
  source_port: string
  target: string
  target_port: string
}

export interface PipelineSpec {
  name: string
  nodes: NodeSpec[]
  edges: EdgeSpec[]
}

export interface ValidationIssue {
  message: string
  node_id: string | null
  edge_index: number | null
  field: string | null
}

export interface ValidationResult {
  valid: boolean
  issues: ValidationIssue[]
  order: string[]
}

export type ProcessorNodeData = {
  pluginId: string
  /** Only values that differ from the schema defaults are stored. */
  config: ConfigValues
}

export type ProcessorNode = Node<ProcessorNodeData, 'processor'>
export type PipelineEdge = Edge<{ portType?: string }>
