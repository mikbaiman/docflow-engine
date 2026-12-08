import { useEffect } from 'react'

import { examplePipeline } from '@/lib/pipeline'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'

/** Loads the plugin catalog once and seeds the canvas with an example on first launch. */
export function usePluginCatalog() {
  const status = useCatalogStore((s) => s.status)
  const load = useCatalogStore((s) => s.load)

  useEffect(() => {
    if (status === 'idle') void load()
  }, [status, load])

  useEffect(() => {
    if (status !== 'ready') return
    const { initialized, loadSpec } = usePipelineStore.getState()
    if (initialized) return
    const { exampleWorkflows, pluginList } = useCatalogStore.getState()
    // Prefer the richest bundled example; fall back to a built-in starter graph.
    const preset = exampleWorkflows.at(-1)
    loadSpec(preset ? preset.pipeline : examplePipeline(pluginList))
  }, [status])
}
