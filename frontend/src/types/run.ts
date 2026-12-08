/** Mirrors `docflow/schemas/run.py` and `batch.py`. */
import type { PipelineSpec } from './pipeline'

export type NodeStatus =
  | 'pending'
  | 'running'
  | 'done'
  | 'cached'
  | 'skipped'
  | 'failed'
  | 'awaiting_user_input'
export type RunStatus = 'queued' | 'running' | 'completed' | 'failed' | 'awaiting_input'

export interface ArtifactRef {
  id: string
  port_type: string
  media_type: string
}

/** Editor payload of a node paused for human input. */
export interface InteractionRequest {
  kind: string
  payload: Record<string, ArtifactRef>
  response_ports: string[]
  params: Record<string, unknown>
}

export interface NodeRunState {
  status: NodeStatus
  outputs: Record<string, ArtifactRef>
  error: string | null
  duration_ms: number | null
  interaction: InteractionRequest | null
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
  awaiting: number
}

export interface Run {
  id: string
  batch_id: string | null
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
