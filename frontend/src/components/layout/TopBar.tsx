import { AlertTriangle, CircleCheck, FileDown, FileUp, Loader2, Play, Sparkles, Trash2 } from 'lucide-react'
import { useRef } from 'react'

import { Button } from '@/components/ui/Button'
import { examplePipeline, toPipelineSpec } from '@/lib/pipeline'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'
import { isActive, useRunStore } from '@/store/runStore'
import type { PipelineSpec } from '@/types/pipeline'

function RunStatusText() {
  const run = useRunStore((s) => s.run)
  const runError = useRunStore((s) => s.runError)
  if (runError) return <span className="text-red-600">{runError}</span>
  if (!run) return null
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
  const plugins = useCatalogStore((s) => s.pluginList)
  const batch = useRunStore((s) => s.batch)
  const starting = useRunStore((s) => s.starting)
  const running = useRunStore((s) => isActive(s.run))
  const startRun = useRunStore((s) => s.startRun)
  const fileRef = useRef<HTMLInputElement>(null)

  const currentSpec = () => {
    const { nodes, edges, name: n } = usePipelineStore.getState()
    return toPipelineSpec(nodes, edges, n)
  }

  const exportJson = () => {
    const blob = new Blob([JSON.stringify(currentSpec(), null, 2)], { type: 'application/json' })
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
      loadSpec(JSON.parse(await file.text()) as PipelineSpec)
    } catch {
      window.alert('Could not read that file as a docflow pipeline.')
    }
  }

  const disabledReason = !batch
    ? 'Upload images first'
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

      <div className="flex items-center gap-0.5">
        <Button variant="ghost" size="icon" title="Export pipeline JSON" onClick={exportJson}>
          <FileDown className="size-4" />
        </Button>
        <Button variant="ghost" size="icon" title="Import pipeline JSON" onClick={() => fileRef.current?.click()}>
          <FileUp className="size-4" />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          title="Load example pipeline"
          onClick={() => loadSpec(examplePipeline(plugins))}
        >
          <Sparkles className="size-4" />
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
        title={disabledReason ?? 'Run pipeline on the whole batch'}
        onClick={() => void startRun(currentSpec())}
      >
        {running || starting ? (
          <Loader2 className="size-4 animate-spin" />
        ) : (
          <Play className="size-3.5 fill-current" />
        )}
        Run{batch ? ` on ${batch.items.length}` : ''}
      </Button>
    </header>
  )
}
