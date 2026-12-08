import { ChevronLeft, ChevronRight, Download, Eye, EyeOff, FileArchive } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'

import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { cn } from '@/lib/cn'
import { isPreviewable, portColor } from '@/lib/ports'
import { api } from '@/services/api'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'
import { useRunStore } from '@/store/runStore'

function TextPreview({ artifactId, json }: { artifactId: string; json: boolean }) {
  const [data, setData] = useState<string>('Loading…')
  useEffect(() => {
    let alive = true
    const load = json
      ? api.getArtifactJson(artifactId).then((d) => JSON.stringify(d, null, 2))
      : api.getArtifactText(artifactId)
    load
      .then((d) => alive && setData(d))
      .catch((e: Error) => alive && setData(e.message))
    return () => {
      alive = false
    }
  }, [artifactId, json])
  return (
    <pre className="max-h-full w-full max-w-xl overflow-auto rounded-xl bg-zinc-900 p-4 font-mono text-xs text-zinc-100">
      {data}
    </pre>
  )
}

/** Modal for inspecting a node's intermediate/final outputs across the batch. */
export function ArtifactViewer() {
  const viewer = useRunStore((s) => s.viewer)
  const run = useRunStore((s) => s.run)
  const batch = useRunStore((s) => s.batch)
  const openViewer = useRunStore((s) => s.openViewer)
  const close = useRunStore((s) => s.closeViewer)
  const portTypes = useCatalogStore((s) => s.portTypes)
  const node = usePipelineStore((s) => s.nodes.find((n) => n.id === viewer?.nodeId))
  const manifest = useCatalogStore((s) => (node ? s.plugins[node.data.pluginId] : undefined))
  const [showSource, setShowSource] = useState(false)

  const count = run?.items.length ?? 0
  const go = useCallback(
    (delta: number) => {
      if (!viewer || !count) return
      openViewer({ ...viewer, itemIndex: (viewer.itemIndex + delta + count) % count })
    },
    [viewer, count, openViewer],
  )

  useEffect(() => {
    if (!viewer) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowLeft') go(-1)
      if (e.key === 'ArrowRight') go(1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [viewer, go])

  if (!viewer || !run || !manifest) return null
  const item = run.items[viewer.itemIndex]
  const state = item?.nodes[viewer.nodeId]
  const ref = state?.outputs[viewer.port]
  const source = batch?.items.find((b) => b.id === item?.item_id)
  const shownId = showSource && source ? source.artifact_id : ref?.id

  return (
    <Modal
      open
      onClose={close}
      title={
        <span className="flex items-center gap-2">
          {manifest.name}
          {state && <StatusBadge status={state.status} />}
        </span>
      }
      subtitle={`${item?.filename ?? ''} · ${viewer.itemIndex + 1} of ${count}${
        state?.duration_ms != null ? ` · ${state.duration_ms.toFixed(0)} ms` : ''
      }`}
      actions={
        <>
          {source && (
            <Button
              size="sm"
              variant={showSource ? 'primary' : 'secondary'}
              onMouseDown={() => setShowSource(true)}
              onMouseUp={() => setShowSource(false)}
              onMouseLeave={() => setShowSource(false)}
              title="Hold to compare with the original upload"
            >
              {showSource ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />} Original
            </Button>
          )}
          {ref && (
            <a
              href={api.artifactUrl(ref.id)}
              target="_blank"
              rel="noreferrer"
              download
              className="inline-flex h-7 items-center gap-1.5 rounded-md border border-zinc-200 bg-white px-2.5 text-xs font-medium text-zinc-700 shadow-xs hover:bg-zinc-50"
            >
              <Download className="size-3.5" /> Download
            </a>
          )}
        </>
      }
    >
      <div className="flex items-center gap-1 border-b border-zinc-100 px-5 py-2">
        {manifest.outputs.map((p) => (
          <button
            key={p.name}
            type="button"
            onClick={() => openViewer({ ...viewer, port: p.name })}
            className={cn(
              'flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition',
              p.name === viewer.port ? 'bg-zinc-900 text-white' : 'text-zinc-500 hover:bg-zinc-100',
            )}
          >
            <span className="size-2 rounded-full" style={{ background: portColor(p.type, portTypes) }} />
            {p.label}
          </button>
        ))}
      </div>

      <div className="checkerboard relative flex h-[65vh] items-center justify-center p-4">
        {shownId && (showSource || isPreviewable(ref?.port_type ?? '', portTypes)) ? (
          <img
            key={shownId}
            src={api.previewUrl(shownId, 2048)}
            alt="artifact"
            className="max-h-full max-w-full rounded object-contain shadow-sm"
          />
        ) : ref && ref.media_type === 'application/zip' ? (
          <div className="flex flex-col items-center gap-3 rounded-2xl bg-white p-8 text-center shadow-sm ring-1 ring-zinc-200">
            <FileArchive className="size-8 text-zinc-400" strokeWidth={1.5} />
            <p className="text-sm font-medium text-zinc-800">{item?.filename} · zip archive</p>
            <a
              href={api.artifactUrl(ref.id)}
              download={`${(item?.filename ?? 'bundle').replace(/\.[^.]+$/, '')}.zip`}
              className="inline-flex h-9 items-center gap-2 rounded-lg bg-zinc-900 px-3.5 text-sm font-medium text-white hover:bg-zinc-800"
            >
              <Download className="size-4" /> Download .zip
            </a>
          </div>
        ) : ref ? (
          <TextPreview artifactId={ref.id} json={ref.media_type === 'application/json'} />
        ) : (
          <p className="text-sm text-zinc-500">{state?.error ?? 'No output for this item.'}</p>
        )}
        {count > 1 && (
          <>
            <Button
              size="icon"
              className="absolute top-1/2 left-4 -translate-y-1/2 rounded-full"
              onClick={() => go(-1)}
              aria-label="Previous image"
            >
              <ChevronLeft className="size-4" />
            </Button>
            <Button
              size="icon"
              className="absolute top-1/2 right-4 -translate-y-1/2 rounded-full"
              onClick={() => go(1)}
              aria-label="Next image"
            >
              <ChevronRight className="size-4" />
            </Button>
          </>
        )}
      </div>

      {count > 1 && (
        <div className="flex gap-2 overflow-x-auto border-t border-zinc-100 px-5 py-3">
          {run.items.map((it, i) => {
            const thumb = it.nodes[viewer.nodeId]?.outputs[viewer.port]
            return (
              <button
                key={it.item_id}
                type="button"
                onClick={() => openViewer({ ...viewer, itemIndex: i })}
                className={cn(
                  'checkerboard size-14 shrink-0 overflow-hidden rounded-lg ring-1 transition',
                  i === viewer.itemIndex ? 'ring-2 ring-zinc-900' : 'ring-zinc-200 hover:ring-zinc-400',
                )}
                title={it.filename}
              >
                {thumb && isPreviewable(thumb.port_type, portTypes) && (
                  <img src={api.previewUrl(thumb.id, 128)} alt="" className="h-full w-full object-cover" />
                )}
              </button>
            )
          })}
        </div>
      )}
    </Modal>
  )
}
