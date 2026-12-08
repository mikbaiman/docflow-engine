/** Thin, typed client for the docflow REST API. The only module that knows about URLs. */
import type { ExampleCatalog } from '@/types/examples'
import type { PipelineSpec, ValidationResult } from '@/types/pipeline'
import type { PluginCatalog } from '@/types/plugin'
import type { Batch, Run } from '@/types/run'

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? ''

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, message: string, detail: unknown) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}/api${path}`, init)
  } catch {
    throw new ApiError(0, 'Cannot reach the docflow API. Is the backend running?', null)
  }
  if (!res.ok) {
    let detail: unknown = null
    try {
      detail = ((await res.json()) as { detail?: unknown }).detail
    } catch {
      /* non-JSON error body */
    }
    const message =
      typeof detail === 'string'
        ? detail
        : typeof detail === 'object' && detail && 'message' in detail
          ? String((detail as { message: unknown }).message)
          : `${res.status} ${res.statusText}`
    throw new ApiError(res.status, message, detail)
  }
  return (await res.json()) as T
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  getCatalog: () => request<PluginCatalog>('/plugins'),
  reloadPlugins: () => request<PluginCatalog>('/plugins/reload', { method: 'POST' }),

  uploadBatch: (files: File[]) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f, f.name))
    return request<Batch>('/batches', { method: 'POST', body: form })
  },

  getExamples: () => request<ExampleCatalog>('/examples'),
  createSampleBatch: () => request<Batch>('/examples/sample-batch', { method: 'POST' }),

  validatePipeline: (pipeline: PipelineSpec, signal?: AbortSignal) =>
    request<ValidationResult>('/pipelines/validate', { ...json(pipeline), signal }),

  /** `batchId` may be null when the pipeline has a batch-providing source (IIIF). */
  startRun: (pipeline: PipelineSpec, batchId: string | null) =>
    request<Run>('/runs', json({ pipeline, batch_id: batchId })),
  /** Resume a node paused for human input; one multipart field per response port. */
  submitInput: (runId: string, itemId: string, nodeId: string, fields: Record<string, Blob>) => {
    const form = new FormData()
    Object.entries(fields).forEach(([name, blob]) => form.append(name, blob, `${name}.png`))
    return request<Run>(`/runs/${runId}/items/${itemId}/nodes/${nodeId}/input`, {
      method: 'POST',
      body: form,
    })
  },
  nodeDownloadUrl: (runId: string, nodeId: string) =>
    `${BASE}/api/runs/${runId}/nodes/${nodeId}/download`,
  getRun: (runId: string) => request<Run>(`/runs/${runId}`),

  getArtifactJson: <T = unknown>(artifactId: string) => request<T>(`/artifacts/${artifactId}`),
  getArtifactText: async (artifactId: string) => {
    const res = await fetch(`${BASE}/api/artifacts/${artifactId}`)
    if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText}`, null)
    return res.text()
  },
  artifactUrl: (artifactId: string) => `${BASE}/api/artifacts/${artifactId}`,
  previewUrl: (artifactId: string, size = 512) =>
    `${BASE}/api/artifacts/${artifactId}/preview?size=${size}`,
}
