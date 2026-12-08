import { create } from 'zustand'

import type { PortTypeMap } from '@/lib/ports'
import { api } from '@/services/api'
import type { PluginLoadError, PluginManifest } from '@/types/plugin'

interface CatalogState {
  status: 'idle' | 'loading' | 'ready' | 'error'
  error: string | null
  plugins: Record<string, PluginManifest>
  pluginList: PluginManifest[]
  portTypes: PortTypeMap
  loadErrors: PluginLoadError[]
  load: (opts?: { rescan?: boolean }) => Promise<void>
}

export const useCatalogStore = create<CatalogState>()((set) => ({
  status: 'idle',
  error: null,
  plugins: {},
  pluginList: [],
  portTypes: {},
  loadErrors: [],
  load: async ({ rescan = false } = {}) => {
    set({ status: 'loading', error: null })
    try {
      const catalog = rescan ? await api.reloadPlugins() : await api.getCatalog()
      set({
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
