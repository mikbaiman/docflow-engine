import { Braces } from 'lucide-react'

import { StatusBadge } from '@/components/ui/StatusBadge'
import { isImageType } from '@/lib/ports'
import { api } from '@/services/api'
import { useCatalogStore } from '@/store/catalogStore'
import { useRunStore } from '@/store/runStore'
import type { PluginManifest } from '@/types/plugin'

/** Per batch-item thumbnails of a node's outputs from the latest run. */
export function NodeOutputs({ nodeId, manifest }: { nodeId: string; manifest: PluginManifest }) {
  const run = useRunStore((s) => s.run)
  const openViewer = useRunStore((s) => s.openViewer)
  const portTypes = useCatalogStore((s) => s.portTypes)

  if (!run || !run.order.includes(nodeId)) {
    return <p className="text-xs text-zinc-400">Run the pipeline to preview this node’s outputs.</p>
  }
  const primary =
    manifest.outputs.find((p) => isImageType(p.type, portTypes)) ?? manifest.outputs[0]
  if (!primary) return null

  return (
    <div className="grid grid-cols-3 gap-2">
      {run.items.map((item, index) => {
        const state = item.nodes[nodeId]
        const ref = state?.outputs[primary.name]
        const image = ref && isImageType(ref.port_type, portTypes)
        return (
          <button
            key={item.item_id}
            type="button"
            disabled={!ref}
            onClick={() => openViewer({ nodeId, port: primary.name, itemIndex: index })}
            title={state?.error ?? item.filename}
            className="group relative aspect-square overflow-hidden rounded-lg ring-1 ring-zinc-200 transition enabled:hover:ring-zinc-400 checkerboard"
          >
            {ref && image && (
              <img
                src={api.previewUrl(ref.id, 192)}
                alt={item.filename}
                className="h-full w-full object-contain"
                loading="lazy"
              />
            )}
            {ref && !image && (
              <Braces className="absolute inset-0 m-auto size-5 text-emerald-500" />
            )}
            {!ref && state && (
              <span className="absolute inset-0 flex items-center justify-center">
                <StatusBadge status={state.status} />
              </span>
            )}
            <span className="absolute inset-x-0 bottom-0 truncate bg-white/85 px-1 py-0.5 text-[9px] text-zinc-600 backdrop-blur">
              {item.filename}
            </span>
          </button>
        )
      })}
    </div>
  )
}
