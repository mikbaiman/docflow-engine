import { useReactFlow } from '@xyflow/react'
import { AlertTriangle, RefreshCw, Search } from 'lucide-react'
import { useMemo, useState } from 'react'

import { Button } from '@/components/ui/Button'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'

import { PaletteItem } from './PaletteItem'

export function NodePalette() {
  const plugins = useCatalogStore((s) => s.pluginList)
  const status = useCatalogStore((s) => s.status)
  const loadErrors = useCatalogStore((s) => s.loadErrors)
  const load = useCatalogStore((s) => s.load)
  const addNode = usePipelineStore((s) => s.addNode)
  const { screenToFlowPosition } = useReactFlow()
  const [query, setQuery] = useState('')

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase()
    const filtered = plugins.filter(
      (p) => !q || `${p.name} ${p.category} ${p.description}`.toLowerCase().includes(q),
    )
    const byCategory = new Map<string, typeof plugins>()
    for (const p of filtered) byCategory.set(p.category, [...(byCategory.get(p.category) ?? []), p])
    const order = ['Sources', 'Preprocessing']
    return [...byCategory.entries()].sort(([a], [b]) => {
      const ia = order.indexOf(a)
      const ib = order.indexOf(b)
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b)
    })
  }, [plugins, query])

  const addAtCenter = (pluginId: string) => {
    const rect = document.querySelector('.react-flow')?.getBoundingClientRect()
    const center = rect
      ? { x: rect.left + rect.width / 2 - 120, y: rect.top + rect.height / 2 - 60 }
      : { x: 400, y: 300 }
    const jitter = () => Math.round((Math.random() - 0.5) * 60)
    const pos = screenToFlowPosition(center)
    addNode(pluginId, { x: pos.x + jitter(), y: pos.y + jitter() })
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between px-4 pt-4 pb-2">
        <h2 className="text-[11px] font-semibold tracking-wider text-zinc-400 uppercase">Nodes</h2>
        <Button
          variant="ghost"
          size="icon"
          className="size-6"
          title="Rescan plugin directory"
          onClick={() => void load({ rescan: true })}
        >
          <RefreshCw className={`size-3.5 ${status === 'loading' ? 'animate-spin' : ''}`} />
        </Button>
      </div>
      <div className="px-3 pb-2">
        <label className="flex h-8 items-center gap-2 rounded-lg border border-zinc-200 bg-white px-2.5 text-sm shadow-xs focus-within:border-zinc-400">
          <Search className="size-3.5 text-zinc-400" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search nodes"
            className="w-full bg-transparent text-xs outline-none placeholder:text-zinc-400"
          />
        </label>
      </div>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-3 pb-4">
        {groups.map(([category, items]) => (
          <div key={category}>
            <h3 className="mb-1.5 px-1 text-[11px] font-medium text-zinc-500">{category}</h3>
            <div className="space-y-1">
              {items.map((p) => (
                <PaletteItem key={p.id} plugin={p} onAdd={() => addAtCenter(p.id)} />
              ))}
            </div>
          </div>
        ))}
        {status === 'ready' && groups.length === 0 && (
          <p className="px-1 text-xs text-zinc-400">No nodes match “{query}”.</p>
        )}
        {loadErrors.length > 0 && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-[11px] text-amber-800">
            <div className="mb-1 flex items-center gap-1.5 font-semibold">
              <AlertTriangle className="size-3.5" /> {loadErrors.length} plugin(s) failed to load
            </div>
            {loadErrors.map((e) => (
              <p key={e.source} className="truncate" title={e.error}>
                <code>{e.source}</code>: {e.error}
              </p>
            ))}
          </div>
        )}
      </div>
    </section>
  )
}
