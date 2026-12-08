import { Braces, Brush, Download, FileArchive, FileCode2 } from 'lucide-react'

import { StatusBadge } from '@/components/ui/StatusBadge'
import { isPreviewable } from '@/lib/ports'
import { api } from '@/services/api'
import { useCatalogStore } from '@/store/catalogStore'
import { useRunStore } from '@/store/runStore'
import type { PluginManifest } from '@/types/plugin'

/** Per batch-item thumbnails of a node's outputs from the latest run. */
export function NodeOutputs({ nodeId, manifest }: { nodeId: string; manifest: PluginManifest }) {
  const run = useRunStore((s) => s.run)
  const openViewer = useRunStore((s) => s.openViewer)
  const openEditor = useRunStore((s) => s.openEditor)
  const portTypes = useCatalogStore((s) => s.portTypes)

  if (!run || !run.order.includes(nodeId)) {
    return <p className="text-xs text-zinc-400">Run the pipeline to preview this node’s outputs.</p>
  }
  const primary =
    manifest.outputs.find((p) => isPreviewable(p.type, portTypes)) ?? manifest.outputs[0]
  if (!primary) return null

  const hasOutputs = run.items.some((it) => Object.keys(it.nodes[nodeId]?.outputs ?? {}).length)
  const NonImageIcon = (t: string) =>
    t === 'ARCHIVE_ZIP' ? FileArchive : t === 'XML_DOCUMENT' ? FileCode2 : Braces

  return (
    <div className="space-y-2">
    {hasOutputs && (
      <a
        href={api.nodeDownloadUrl(run.id, nodeId)}
        download
        className="flex h-8 items-center justify-center gap-1.5 rounded-lg border border-zinc-200 bg-white text-xs font-medium text-zinc-700 shadow-xs transition hover:bg-zinc-50"
      >
        <Download className="size-3.5" /> Download all outputs (.zip)
      </a>
    )}
    <div className="grid grid-cols-3 gap-2">
      {run.items.map((item, index) => {
        const state = item.nodes[nodeId]
        const ref = state?.outputs[primary.name]
        const image = ref && isPreviewable(ref.port_type, portTypes)
        const awaiting = state?.status === 'awaiting_user_input' ? state.interaction : null
        if (awaiting) {
          const bg = awaiting.payload.image
          return (
            <button
              key={item.item_id}
              type="button"
              onClick={() => openEditor({ nodeId, itemIndex: index })}
              title={`${item.filename} – needs your input`}
              className="group relative aspect-square overflow-hidden rounded-lg ring-2 ring-violet-400 transition hover:ring-violet-600"
            >
              {bg && (
                <img src={api.previewUrl(bg.id, 192)} alt={item.filename} className="h-full w-full object-cover opacity-60" />
              )}
              <span className="absolute inset-0 flex flex-col items-center justify-center gap-1 text-[10px] font-semibold text-violet-700">
                <span className="flex size-7 items-center justify-center rounded-full bg-white shadow">
                  <Brush className="size-3.5" />
                </span>
                Review
              </span>
              <span className="absolute inset-x-0 bottom-0 truncate bg-white/85 px-1 py-0.5 text-[9px] text-zinc-600 backdrop-blur">
                {item.filename}
              </span>
            </button>
          )
        }
        const Icon = NonImageIcon(ref?.port_type ?? '')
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
            {ref && !image && <Icon className="absolute inset-0 m-auto size-5 text-zinc-500" />}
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
    </div>
  )
}
