/** Mirrors `docflow/schemas/run.py` and `batch.py`. */
import type { PipelineSpec } from './pipeline'

export type NodeStatus = 'pending' | 'running' | 'done' | 'cached' | 'skipped' | 'failed' | 'waiting'
export type RunStatus = 'queued' | 'running' | 'completed' | 'failed'

export interface ArtifactRef {
  id: string
  port_type: string
  media_type: string
}

export interface NodeRunState {
  status: NodeStatus
  outputs: Record<string, ArtifactRef>
  error: string | null
  duration_ms: number | null
}

export interface ItemRunState {
  item_id: string
  filename: string
  nodes: Record<string, NodeRunState>
}

export interface NodeSummary {
  status: NodeStatus
  done: number
  total: number
  failed: number
}

export interface Run {
  id: string
  batch_id: string
  status: RunStatus
  created_at: string
  finished_at: string | null
  pipeline: PipelineSpec
  order: string[]
  items: ItemRunState[]
  error: string | null
  node_summary: Record<string, NodeSummary>
}

export interface BatchItem {
  id: string
  filename: string
  artifact_id: string
  width: number
  height: number
  mode: string
}

export interface Batch {
  id: string
  created_at: string
  items: BatchItem[]
}
