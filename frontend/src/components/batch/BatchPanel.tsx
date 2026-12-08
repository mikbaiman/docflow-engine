import { Images, ImagePlus, Loader2, X } from 'lucide-react'
import { useRef, useState, type DragEvent } from 'react'

import { Button } from '@/components/ui/Button'
import { cn } from '@/lib/cn'
import { api } from '@/services/api'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'
import { useRunStore } from '@/store/runStore'

const ACCEPT = 'image/png,image/jpeg,image/tiff,image/bmp,image/webp,.tif,.tiff'

/** Multi-image uploader + thumbnail strip of the current batch. */
export function BatchPanel() {
  const batch = useRunStore((s) => s.batch)
  const uploading = useRunStore((s) => s.uploading)
  const uploadError = useRunStore((s) => s.uploadError)
  const upload = useRunStore((s) => s.upload)
  const clearBatch = useRunStore((s) => s.clearBatch)
  const loadSampleBatch = useRunStore((s) => s.loadSampleBatch)
  const sampleCount = useCatalogStore((s) => s.sampleImages.length)
  const plugins = useCatalogStore((s) => s.plugins)
  const provider = usePipelineStore((s) =>
    s.nodes.map((n) => plugins[n.data.pluginId]).find((p) => p?.provides_batch),
  )
  const inputRef = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    void upload(Array.from(e.dataTransfer.files))
  }

  return (
    <section className="border-t border-zinc-200/70 p-3">
      <div className="mb-2 flex items-center justify-between px-1">
        <h2 className="text-[11px] font-semibold tracking-wider text-zinc-400 uppercase">
          Batch {batch && <span className="text-zinc-500 normal-case">· {batch.items.length} images</span>}
        </h2>
        {batch && (
          <Button variant="ghost" size="icon" className="size-6" title="Clear batch" onClick={clearBatch}>
            <X className="size-3.5" />
          </Button>
        )}
      </div>

      {provider && (
        <p className="mb-2 rounded-lg bg-sky-50 px-2.5 py-2 text-[11px] leading-snug text-sky-800">
          This pipeline gets its pages from <b className="font-semibold">{provider.name}</b>; uploaded
          images are not used.
        </p>
      )}
      {batch && batch.items.length > 0 && (
        <div className="mb-2 grid max-h-40 grid-cols-4 gap-1.5 overflow-y-auto">
          {batch.items.map((item) => (
            <div
              key={item.id}
              title={`${item.filename} · ${item.width}×${item.height} · ${item.mode}`}
              className="checkerboard aspect-square overflow-hidden rounded-md ring-1 ring-zinc-200"
            >
              <img
                src={api.previewUrl(item.artifact_id, 128)}
                alt={item.filename}
                className="h-full w-full object-cover"
                loading="lazy"
              />
            </div>
          ))}
        </div>
      )}

      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={cn(
          'flex w-full flex-col items-center gap-1 rounded-xl border border-dashed px-3 py-4 text-center transition',
          over ? 'border-indigo-400 bg-indigo-50/60' : 'border-zinc-300 bg-white hover:border-zinc-400',
        )}
      >
        {uploading ? (
          <Loader2 className="size-5 animate-spin text-zinc-400" />
        ) : (
          <ImagePlus className="size-5 text-zinc-400" strokeWidth={1.5} />
        )}
        <span className="text-xs font-medium text-zinc-700">
          {uploading ? 'Uploading…' : batch ? 'Replace batch' : 'Upload images'}
        </span>
        <span className="text-[10px] text-zinc-400">Drop JPEG · PNG · TIFF, or click to browse</span>
      </button>
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        multiple
        hidden
        onChange={(e) => {
          void upload(Array.from(e.target.files ?? []))
          e.target.value = ''
        }}
      />
      {sampleCount > 0 && (
        <Button
          size="sm"
          variant="ghost"
          className="mt-1.5 w-full"
          disabled={uploading}
          onClick={() => void loadSampleBatch()}
        >
          <Images className="size-3.5" /> Use {sampleCount} sample images
        </Button>
      )}
      {uploadError && <p className="mt-2 text-[11px] text-red-600">{uploadError}</p>}
    </section>
  )
}
