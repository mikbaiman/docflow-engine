import { useReactFlow } from '@xyflow/react'
import { ChevronDown, Images, Sparkles, Workflow } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { Button } from '@/components/ui/Button'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'
import { useRunStore } from '@/store/runStore'
import type { ExampleWorkflow } from '@/types/examples'

/** "Load Example Workflow" dropdown fed by `GET /api/examples`. */
export function ExamplesMenu() {
  const workflows = useCatalogStore((s) => s.exampleWorkflows)
  const sampleCount = useCatalogStore((s) => s.sampleImages.length)
  const loadSpec = usePipelineStore((s) => s.loadSpec)
  const loadSampleBatch = useRunStore((s) => s.loadSampleBatch)
  const { fitView } = useReactFlow()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const choose = (workflow: ExampleWorkflow) => {
    loadSpec(workflow.pipeline)
    setOpen(false)
    setTimeout(() => void fitView({ padding: 0.2, duration: 300, maxZoom: 1.1 }), 60)
  }

  return (
    <div ref={ref} className="relative">
      <Button
        size="sm"
        variant="secondary"
        onClick={() => setOpen(!open)}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <Sparkles className="size-3.5" /> Examples
        <ChevronDown className="size-3 text-zinc-400" />
      </Button>
      {open && (
        <div
          role="menu"
          className="absolute top-full left-0 z-40 mt-1.5 w-80 overflow-hidden rounded-xl border border-zinc-200 bg-white p-1 shadow-lg"
        >
          <div className="px-2.5 pt-1.5 pb-1 text-[10px] font-semibold tracking-wider text-zinc-400 uppercase">
            Load example workflow
          </div>
          {workflows.length === 0 && (
            <p className="px-2.5 py-2 text-xs text-zinc-400">No example workflows found.</p>
          )}
          {workflows.map((w) => (
            <button
              key={w.id}
              type="button"
              role="menuitem"
              onClick={() => choose(w)}
              className="flex w-full gap-2.5 rounded-lg px-2.5 py-2 text-left hover:bg-zinc-50"
            >
              <Workflow className="mt-0.5 size-4 shrink-0 text-zinc-500" strokeWidth={1.75} />
              <span className="min-w-0">
                <span className="block text-xs font-medium text-zinc-900">{w.name}</span>
                <span className="block text-[11px] leading-snug text-zinc-500">{w.description}</span>
                <span className="mt-1 block text-[10px] text-zinc-400">
                  {w.pipeline.nodes.length} nodes · {w.pipeline.edges.length} connections
                </span>
              </span>
            </button>
          ))}
          {sampleCount > 0 && (
            <>
              <div className="my-1 border-t border-zinc-100" />
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  void loadSampleBatch()
                  setOpen(false)
                }}
                className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-xs font-medium text-zinc-700 hover:bg-zinc-50"
              >
                <Images className="size-4 text-zinc-500" strokeWidth={1.75} />
                Use the {sampleCount} sample images as batch
              </button>
            </>
          )}
        </div>
      )}
    </div>
  )
}
