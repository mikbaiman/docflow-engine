/** Mirrors `docflow/schemas/plugin.py`. */

export interface PortSchema {
  name: string
  type: string
  label: string
  description: string
  optional: boolean
}

export interface PortTypeSchema {
  id: string
  label: string
  color: string
  description: string
  parent: string | null
  media_type: string
  /** The artifact viewer can render values of this type as an image. */
  previewable: boolean
}

/** The subset of JSON Schema that Pydantic emits for plugin configs. */
export interface JsonSchema {
  type?: string | string[]
  title?: string
  description?: string
  default?: unknown
  enum?: unknown[]
  const?: unknown
  minimum?: number
  maximum?: number
  exclusiveMinimum?: number
  exclusiveMaximum?: number
  multipleOf?: number
  minLength?: number
  maxLength?: number
  properties?: Record<string, JsonSchema>
  required?: string[]
  $ref?: string
  $defs?: Record<string, JsonSchema>
  allOf?: JsonSchema[]
  anyOf?: JsonSchema[]
  oneOf?: JsonSchema[]
  'x-step'?: number
  'x-visible-if'?: Record<string, unknown>
  'x-widget'?: 'textarea'
  [key: string]: unknown
}

export interface PluginManifest {
  id: string
  name: string
  category: string
  description: string
  version: string
  icon: string
  inputs: PortSchema[]
  outputs: PortSchema[]
  config_schema: JsonSchema
  execution_mode: 'local' | 'interactive' | 'remote'
  /** Pauses per document for browser input (human in the loop). */
  interactive: boolean
  interaction_kind: string | null
  /** Source node that defines the run's batch itself (e.g. IIIF importer). */
  provides_batch: boolean
  source: string
}

export interface PluginLoadError {
  source: string
  error: string
}

export interface PluginCatalog {
  plugins: PluginManifest[]
  port_types: PortTypeSchema[]
  errors: PluginLoadError[]
}
