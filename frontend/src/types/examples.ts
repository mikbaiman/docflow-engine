/** Mirrors `docflow/schemas/examples.py`. */
import type { PipelineSpec } from './pipeline'

export interface ExampleWorkflow {
  id: string
  name: string
  description: string
  pipeline: PipelineSpec
}

export interface SampleImage {
  filename: string
  size_bytes: number
}

export interface ExampleCatalog {
  workflows: ExampleWorkflow[]
  sample_images: SampleImage[]
}
