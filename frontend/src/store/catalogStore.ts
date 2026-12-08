import { create } from 'zustand'

import type { PortTypeMap } from '@/lib/ports'
import { api } from '@/services/api'
import type { ExampleWorkflow, SampleImage } from '@/types/examples'
import type { PluginLoadError, PluginManifest } from '@/types/plugin'

interface CatalogState {
  status: 'idle' | 'loading' | 'ready' | 'error'
  error: string | null
  plugins: Record<string, PluginManifest>
  pluginList: PluginManifest[]
  portTypes: PortTypeMap
  loadErrors: PluginLoadError[]
  exampleWorkflows: ExampleWorkflow[]
  sampleImages: SampleImage[]
  load: (opts?: { rescan?: boolean }) => Promise<void>
}

export const useCatalogStore = create<CatalogState>()((set) => ({
  status: 'idle',
  error: null,
  plugins: {},
  pluginList: [],
  portTypes: {},
  loadErrors: [],
  exampleWorkflows: [],
  sampleImages: [],
  load: async ({ rescan = false } = {}) => {
    set({ status: 'loading', error: null })
    try {
      const [catalog, examples] = await Promise.all([
        rescan ? api.reloadPlugins() : api.getCatalog(),
        // Examples are optional: the editor works without them.
        api.getExamples().catch(() => ({ workflows: [], sample_images: [] })),
      ])
      set({
        exampleWorkflows: examples.workflows,
        sampleImages: examples.sample_images,
        status: 'ready',
        pluginList: catalog.plugins,
        plugins: Object.fromEntries(catalog.plugins.map((p) => [p.id, p])),
        portTypes: Object.fromEntries(catalog.port_types.map((t) => [t.id, t])),
        loadErrors: catalog.errors,
      })
    } catch (err) {
      set({ status: 'error', error: err instanceof Error ? err.message : String(err) })
    }
  },
}))
