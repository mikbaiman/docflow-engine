import { GripVertical } from 'lucide-react'

import { PLUGIN_DRAG_MIME } from '@/components/canvas/PipelineCanvas'
import { PluginIcon } from '@/components/ui/PluginIcon'
import { portColor } from '@/lib/ports'
import { useCatalogStore } from '@/store/catalogStore'
import type { PluginManifest } from '@/types/plugin'

export function PaletteItem({ plugin, onAdd }: { plugin: PluginManifest; onAdd: () => void }) {
  const portTypes = useCatalogStore((s) => s.portTypes)
  const accent = portColor(plugin.outputs[0]?.type ?? '', portTypes)

  return (
    <button
      type="button"
      draggable
      onDragStart={(e) => {
        e.dataTransfer.setData(PLUGIN_DRAG_MIME, plugin.id)
        e.dataTransfer.effectAllowed = 'move'
      }}
      onClick={onAdd}
      title={plugin.description}
      className="group flex w-full cursor-grab items-center gap-2.5 rounded-lg border border-transparent px-2 py-1.5 text-left transition hover:border-zinc-200 hover:bg-white hover:shadow-xs active:cursor-grabbing"
    >
      <span
        className="flex size-7 shrink-0 items-center justify-center rounded-md"
        style={{ background: `${accent}14`, color: accent }}
      >
        <PluginIcon name={plugin.icon} className="size-3.5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-xs font-medium text-zinc-800">{plugin.name}</span>
        <span className="flex gap-1 pt-0.5">
          {[...plugin.inputs, ...plugin.outputs].map((p, i) => (
            <span
              key={`${p.name}-${i}`}
              className="size-1.5 rounded-full"
              style={{ background: portColor(p.type, portTypes) }}
            />
          ))}
        </span>
      </span>
      <GripVertical className="size-3.5 text-zinc-300 opacity-0 transition group-hover:opacity-100" />
    </button>
  )
}
