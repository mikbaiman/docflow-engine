import { AlertTriangle, Brush, CircleCheck, Download, Loader2, Play, Trash2, Upload } from 'lucide-react'
import { useRef } from 'react'

import { Button } from '@/components/ui/Button'
import { toPipelineSpec } from '@/lib/pipeline'
import { usePipelineStore } from '@/store/pipelineStore'
import { useCatalogStore } from '@/store/catalogStore'
import { awaitingTargets, isActive, useRunStore } from '@/store/runStore'
import type { PipelineSpec } from '@/types/pipeline'

import { ExamplesMenu } from './ExamplesMenu'

function RunStatusText() {
  const run = useRunStore((s) => s.run)
  const runError = useRunStore((s) => s.runError)
  const openEditor = useRunStore((s) => s.openEditor)
  if (runError) return <span className="text-red-600">{runError}</span>
  if (!run) return null
  if (run.status === 'awaiting_input') {
    const waiting = awaitingTargets(run)
    return (
      <button
        type="button"
        onClick={() => waiting[0] && openEditor(waiting[0])}
        className="flex items-center gap-1.5 rounded-full bg-violet-100 px-2.5 py-1 font-medium whitespace-nowrap text-violet-700 transition hover:bg-violet-200"
        title="Open the editor for the next document waiting for you"
      >
        <Brush className="size-3.5" /> {waiting.length} need input · Review
      </button>
    )
  }
  if (run.error) return <span className="text-red-600">{run.error}</span>
  const total = run.items.length * run.order.length
  const done = Object.values(run.node_summary).reduce((acc, n) => acc + n.done, 0)
  if (isActive(run)) {
    return (
      <span className="flex items-center gap-1.5 text-blue-600">
        <Loader2 className="size-3.5 animate-spin" /> Running · {done}/{total} steps
      </span>
    )
  }
  return run.status === 'completed' ? (
    <span className="flex items-center gap-1.5 text-emerald-700">
      <CircleCheck className="size-3.5" /> Completed {run.items.length} image(s)
    </span>
  ) : (
    <span className="flex items-center gap-1.5 text-red-600">
      <AlertTriangle className="size-3.5" /> Run finished with errors
    </span>
  )
}

export function TopBar() {
  const name = usePipelineStore((s) => s.name)
  const setName = usePipelineStore((s) => s.setName)
  const issueCount = usePipelineStore((s) => s.issues.length)
  const nodeCount = usePipelineStore((s) => s.nodes.length)
  const loadSpec = usePipelineStore((s) => s.loadSpec)
  const clear = usePipelineStore((s) => s.clear)
  const batch = useRunStore((s) => s.batch)
  const starting = useRunStore((s) => s.starting)
  const running = useRunStore((s) => isActive(s.run))
  const startRun = useRunStore((s) => s.startRun)
  const fileRef = useRef<HTMLInputElement>(null)
  const plugins = useCatalogStore((s) => s.plugins)
  const providerNode = usePipelineStore((s) =>
    s.nodes.find((n) => plugins[n.data.pluginId]?.provides_batch),
  )
  const providerName = providerNode ? plugins[providerNode.data.pluginId]?.name : undefined

  const currentSpec = () => {
    const { nodes, edges, name: n } = usePipelineStore.getState()
    return toPipelineSpec(nodes, edges, n)
  }

  const exportJson = () => {
    const doc = { format: 'docflow.workflow/v1', exported_at: new Date().toISOString(), ...currentSpec() }
    const blob = new Blob([JSON.stringify(doc, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = Object.assign(document.createElement('a'), {
      href: url,
      download: `${name.replace(/\W+/g, '-').toLowerCase() || 'pipeline'}.json`,
    })
    a.click()
    URL.revokeObjectURL(url)
  }

  const importJson = async (file: File) => {
    try {
      const raw = JSON.parse(await file.text()) as Partial<PipelineSpec> & {
        pipeline?: PipelineSpec
      }
      // Accept an exported workflow, a bare PipelineSpec, or an examples/workflows preset.
      const spec = raw.pipeline ?? raw
      if (!Array.isArray(spec.nodes) || !Array.isArray(spec.edges)) throw new Error('shape')
      loadSpec({ name: spec.name ?? file.name.replace(/\.json$/, ''), nodes: spec.nodes, edges: spec.edges })
    } catch {
      window.alert('Could not read that file as a docflow workflow (expected nodes + edges).')
    }
  }

  const disabledReason = !batch && !providerNode
    ? 'Upload images first (or add a IIIF importer)'
    : nodeCount === 0
      ? 'Add some nodes'
      : issueCount > 0
        ? 'Fix validation issues first'
        : undefined

  return (
    <header className="flex h-14 shrink-0 items-center gap-3 border-b border-zinc-200/70 bg-white/80 px-4 backdrop-blur">
      <div className="flex items-center gap-2">
        <img src="/favicon.svg" alt="" className="size-7" />
        <span className="text-sm font-semibold tracking-tight text-zinc-900">docflow</span>
      </div>
      <span className="text-zinc-300">/</span>
      <input
        value={name}
        onChange={(e) => setName(e.target.value)}
        className="w-56 rounded-md px-1.5 py-1 text-sm text-zinc-700 outline-none hover:bg-zinc-100 focus:bg-zinc-100"
        aria-label="Pipeline name"
      />

      <ExamplesMenu />
      <div className="flex items-center gap-0.5">
        <Button variant="ghost" size="sm" title="Import workflow JSON" onClick={() => fileRef.current?.click()}>
          <Upload className="size-3.5" /> Import
        </Button>
        <Button variant="ghost" size="sm" title="Export workflow JSON" onClick={exportJson}>
          <Download className="size-3.5" /> Export
        </Button>
        <Button variant="ghost" size="icon" title="Clear canvas" onClick={clear}>
          <Trash2 className="size-4" />
        </Button>
        <input
          ref={fileRef}
          type="file"
          accept="application/json"
          hidden
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) void importJson(f)
            e.target.value = ''
          }}
        />
      </div>

      <div className="flex-1" />

      <div className="text-xs">
        <RunStatusText />
      </div>
      {issueCount > 0 && (
        <span className="flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-xs font-medium text-red-600">
          <AlertTriangle className="size-3.5" /> {issueCount}
        </span>
      )}
      <Button
        variant="primary"
        disabled={!!disabledReason || running || starting}
        title={
          disabledReason ??
          (providerName ? `Run on the pages imported by ${providerName}` : 'Run pipeline on the whole batch')
        }
        onClick={() => void startRun(currentSpec(), !providerNode)}
      >
        {running || starting ? (
          <Loader2 className="size-4 animate-spin" />
        ) : (
          <Play className="size-3.5 fill-current" />
        )}
        {providerNode ? 'Import & run' : `Run${batch ? ` on ${batch.items.length}` : ''}`}
      </Button>
    </header>
  )
}
