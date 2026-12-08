import type { PipelineEdge, PipelineSpec, ProcessorNode } from '@/types/pipeline'
import type { PluginManifest } from '@/types/plugin'

let counter = 0
export const newNodeId = (pluginId: string) =>
  `${pluginId}_${Date.now().toString(36)}${(counter++).toString(36)}`

export function toPipelineSpec(
  nodes: ProcessorNode[],
  edges: PipelineEdge[],
  name = 'Untitled pipeline',
): PipelineSpec {
  return {
    name,
    nodes: nodes.map((n) => ({
      id: n.id,
      plugin: n.data.pluginId,
      config: n.data.config,
      ui: { position: n.position },
    })),
    edges: edges.map((e) => ({
      source: e.source,
      source_port: e.sourceHandle ?? '',
      target: e.target,
      target_port: e.targetHandle ?? '',
    })),
  }
}

export function fromPipelineSpec(spec: PipelineSpec): {
  nodes: ProcessorNode[]
  edges: PipelineEdge[]
} {
  return {
    nodes: spec.nodes.map((n, i) => ({
      id: n.id,
      type: 'processor',
      position: (n.ui?.position as { x: number; y: number } | undefined) ?? { x: i * 280, y: 0 },
      data: { pluginId: n.plugin, config: n.config ?? {} },
    })),
    edges: spec.edges.map((e) => ({
      id: `e:${e.source}.${e.source_port}->${e.target}.${e.target_port}`,
      source: e.source,
      sourceHandle: e.source_port,
      target: e.target,
      targetHandle: e.target_port,
    })),
  }
}

/** Starter graph shown on first launch (only uses plugins that are actually installed). */
export function examplePipeline(plugins: PluginManifest[]): PipelineSpec {
  const has = (id: string) => plugins.some((p) => p.id === id)
  const spec: PipelineSpec = { name: 'Example pipeline', nodes: [], edges: [] }
  const add = (id: string, plugin: string, x: number, y: number) => {
    if (has(plugin)) spec.nodes.push({ id, plugin, config: {}, ui: { position: { x, y } } })
    return has(plugin)
  }
  const link = (source: string, target: string, sp = 'image', tp = 'image') => {
    if (spec.nodes.some((n) => n.id === source) && spec.nodes.some((n) => n.id === target)) {
      spec.edges.push({ source, source_port: sp, target, target_port: tp })
    }
  }
  add('loader', 'image_loader', 0, 120)
  add('rgb', 'rgb_png_converter', 320, 120)
  add('binarize', 'binarization', 660, -80)
  add('segment', 'ai_segmentation', 660, 300)
  link('loader', 'rgb')
  link('rgb', 'binarize')
  link('rgb', 'segment')
  return spec
}
