import {
  Brush,
  Eraser,
  Eye,
  EyeOff,
  Hand,
  Loader2,
  Maximize,
  Minus,
  Plus,
  RotateCcw,
  Trash2,
  Undo2,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

import { Button } from '@/components/ui/Button'
import { cn } from '@/lib/cn'
import { api } from '@/services/api'

import type { EditorProps } from '../types'
import { useMaskCanvas, type Tool } from './useMaskCanvas'

function ToolButton({
  active,
  onClick,
  title,
  children,
}: {
  active?: boolean
  onClick: () => void
  title: string
  children: ReactNode
}) {
  return (
    <button
      type="button"
      title={title}
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        'flex size-8 items-center justify-center rounded-lg transition',
        active ? 'bg-zinc-900 text-white shadow-sm' : 'text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900',
      )}
    >
      {children}
    </button>
  )
}

const Divider = () => <span className="mx-1 h-5 w-px bg-zinc-200" />

/** Pixel.js-style mask editor: paint / erase a segmentation mask on top of the page. */
export function MaskEditorModal({
  request,
  title,
  filename,
  queue,
  submitting,
  onSubmit,
  onClose,
}: EditorProps) {
  const color = typeof request.params.color === 'string' ? request.params.color : '#f59e0b'
  const label = typeof request.params.label === 'string' ? request.params.label : 'foreground'
  const imageRef = request.payload.image
  const maskRef = request.payload.mask
  const viewportRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const cursorRef = useRef<HTMLDivElement>(null)
  const [showImage, setShowImage] = useState(true)
  const [showMask, setShowMask] = useState(true)
  const [opacity, setOpacity] = useState(0.55)
  const [spaceHeld, setSpaceHeld] = useState(false)

  const editor = useMaskCanvas({
    imageUrl: imageRef ? api.artifactUrl(imageRef.id) : '',
    maskUrl: maskRef ? api.artifactUrl(maskRef.id) : null,
    color,
    viewportRef,
    canvasRef,
  })
  const { setTool, setBrushSize, undo, fit, spaceRef } = editor

  // Keyboard shortcuts.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof Element && e.target.closest('input, textarea')) return
      if (e.type === 'keyup') {
        if (e.code === 'Space') {
          spaceRef.current = false
          setSpaceHeld(false)
        }
        return
      }
      const map: Record<string, Tool> = { b: 'brush', e: 'eraser', h: 'pan' }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault()
        undo()
      } else if (e.code === 'Space') {
        e.preventDefault()
        spaceRef.current = true
        setSpaceHeld(true)
      } else if (map[e.key.toLowerCase()]) setTool(map[e.key.toLowerCase()]!)
      else if (e.key === '[') setBrushSize((s) => Math.max(1, Math.round(s / 1.25)))
      else if (e.key === ']') setBrushSize((s) => Math.min(400, Math.round(s * 1.25 + 1)))
      else if (e.key.toLowerCase() === 'm') setShowMask((v) => !v)
      else if (e.key === '0') fit()
      else if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('keyup', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('keyup', onKey)
    }
  }, [undo, setTool, setBrushSize, fit, spaceRef, onClose])

  const panning = editor.tool === 'pan' || spaceHeld
  const { view, size } = editor
  const confirm = async () => onSubmit({ mask: await editor.exportPng() })

  return createPortal(
    <div className="fixed inset-0 z-50 flex p-4">
      <div className="absolute inset-0 bg-zinc-950/50 backdrop-blur-[2px]" />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`${title} – ${filename}`}
        className="relative flex min-w-0 flex-1 flex-col overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-zinc-900/10"
      >
        {/* header */}
        <header className="flex items-center gap-3 border-b border-zinc-100 px-5 py-3">
          <span className="flex size-8 items-center justify-center rounded-lg bg-violet-100 text-violet-700">
            <Brush className="size-4" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-sm font-semibold text-zinc-900">
              {title} <span className="font-normal text-zinc-400">·</span>{' '}
              <span className="font-normal text-zinc-600">{filename}</span>
            </h2>
            <p className="text-xs text-zinc-500">
              Paint the <b className="font-medium text-zinc-700">{label}</b> regions, then confirm
              to resume the pipeline
              {queue.total > 1 && ` · document ${queue.index + 1} of ${queue.total} awaiting review`}
            </p>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close editor">
            <X className="size-4" />
          </Button>
        </header>

        {/* toolbar */}
        <div className="flex flex-wrap items-center gap-1 border-b border-zinc-100 px-4 py-2">
          <ToolButton active={editor.tool === 'brush'} onClick={() => setTool('brush')} title="Brush (B)">
            <Brush className="size-4" />
          </ToolButton>
          <ToolButton active={editor.tool === 'eraser'} onClick={() => setTool('eraser')} title="Eraser (E)">
            <Eraser className="size-4" />
          </ToolButton>
          <ToolButton active={editor.tool === 'pan'} onClick={() => setTool('pan')} title="Pan (H, or hold Space)">
            <Hand className="size-4" />
          </ToolButton>
          <Divider />
          <label className="flex items-center gap-2 px-1 text-xs text-zinc-500" title="Brush size ([ / ])">
            Size
            <input
              type="range"
              className="range w-28"
              min={1}
              max={200}
              value={editor.brushSize}
              style={{ ['--fill' as string]: `${(editor.brushSize / 200) * 100}%` }}
              onChange={(e) => setBrushSize(Number(e.target.value))}
            />
            <span className="w-8 font-mono tabular-nums text-zinc-700">{editor.brushSize}</span>
          </label>
          <Divider />
          <ToolButton active={showImage} onClick={() => setShowImage(!showImage)} title="Toggle page layer">
            {showImage ? <Eye className="size-4" /> : <EyeOff className="size-4" />}
          </ToolButton>
          <span className="text-xs text-zinc-500">Page</span>
          <ToolButton active={showMask} onClick={() => setShowMask(!showMask)} title="Toggle mask layer (M)">
            {showMask ? <Eye className="size-4" /> : <EyeOff className="size-4" />}
          </ToolButton>
          <span className="flex items-center gap-1.5 text-xs text-zinc-500">
            <span className="size-2.5 rounded-full" style={{ background: color }} /> Mask
          </span>
          <input
            type="range"
            className="range ml-2 w-20"
            min={0.1}
            max={1}
            step={0.05}
            value={opacity}
            title="Mask opacity"
            aria-label="Mask opacity"
            style={{ ['--fill' as string]: `${((opacity - 0.1) / 0.9) * 100}%` }}
            onChange={(e) => setOpacity(Number(e.target.value))}
          />
          <div className="flex-1" />
          <ToolButton onClick={() => editor.zoomBy(1 / 1.25)} title="Zoom out">
            <Minus className="size-4" />
          </ToolButton>
          <span className="w-12 text-center font-mono text-xs tabular-nums text-zinc-600">
            {Math.round(view.scale * 100)}%
          </span>
          <ToolButton onClick={() => editor.zoomBy(1.25)} title="Zoom in">
            <Plus className="size-4" />
          </ToolButton>
          <ToolButton onClick={fit} title="Fit to screen (0)">
            <Maximize className="size-4" />
          </ToolButton>
          <Divider />
          <ToolButton onClick={undo} title="Undo (Ctrl/⌘+Z)">
            <Undo2 className={cn('size-4', !editor.canUndo && 'opacity-30')} />
          </ToolButton>
          <ToolButton onClick={editor.reset} title="Reset to the proposed mask">
            <RotateCcw className="size-4" />
          </ToolButton>
          <ToolButton onClick={editor.clear} title="Clear mask">
            <Trash2 className="size-4" />
          </ToolButton>
        </div>

        {/* canvas viewport */}
        <div
          ref={viewportRef}
          className={cn(
            'checkerboard relative min-h-0 flex-1 touch-none overflow-hidden select-none',
            panning ? 'cursor-grab active:cursor-grabbing' : 'cursor-none',
          )}
          {...editor.handlers}
          onPointerMove={(e) => {
            editor.handlers.onPointerMove(e)
            const rect = e.currentTarget.getBoundingClientRect()
            if (cursorRef.current) {
              cursorRef.current.style.transform = `translate(${e.clientX - rect.left}px, ${e.clientY - rect.top}px)`
            }
          }}
          onPointerEnter={() => cursorRef.current && (cursorRef.current.style.opacity = '1')}
          onPointerLeave={() => cursorRef.current && (cursorRef.current.style.opacity = '0')}
        >
          {!size && (
            <div className="absolute inset-0 flex items-center justify-center text-sm text-zinc-500">
              {editor.error ?? <Loader2 className="size-5 animate-spin" />}
            </div>
          )}
          <div
            className="absolute top-0 left-0 origin-top-left"
            style={{
              transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`,
              width: size?.w,
              height: size?.h,
              visibility: size ? 'visible' : 'hidden',
              imageRendering: view.scale > 2 ? 'pixelated' : 'auto',
            }}
          >
            {imageRef && (
              <img
                src={api.artifactUrl(imageRef.id)}
                alt={filename}
                draggable={false}
                className="absolute inset-0 h-full w-full bg-white shadow-lg"
                style={{ opacity: showImage ? 1 : 0 }}
              />
            )}
            <canvas
              ref={canvasRef}
              className="absolute inset-0 h-full w-full"
              style={{ opacity: showMask ? opacity : 0 }}
            />
          </div>
          {!panning && (
            <div
              ref={cursorRef}
              className="pointer-events-none absolute top-0 left-0 opacity-0"
              style={{ willChange: 'transform' }}
            >
              <div
                className={cn(
                  'rounded-full border-2 shadow-[0_0_0_1px_rgba(0,0,0,0.35)]',
                  editor.tool === 'eraser' ? 'border-dashed border-white' : 'border-white',
                )}
                style={{
                  width: editor.brushSize * view.scale,
                  height: editor.brushSize * view.scale,
                  transform: 'translate(-50%, -50%)',
                }}
              />
            </div>
          )}
        </div>

        {/* footer */}
        <footer className="flex items-center gap-3 border-t border-zinc-100 px-5 py-3">
          <p className="hidden flex-1 text-[11px] text-zinc-400 md:block">
            <Kbd>B</Kbd> brush · <Kbd>E</Kbd> eraser · <Kbd>[</Kbd> <Kbd>]</Kbd> size · hold{' '}
            <Kbd>Space</Kbd> to pan · scroll to zoom · <Kbd>M</Kbd> mask · <Kbd>⌘/Ctrl Z</Kbd> undo
          </p>
          <div className="flex-1 md:hidden" />
          <Button variant="secondary" onClick={onClose}>
            Later
          </Button>
          <Button variant="primary" disabled={!size || submitting} onClick={() => void confirm()}>
            {submitting ? <Loader2 className="size-4 animate-spin" /> : <Brush className="size-4" />}
            Confirm &amp; Resume Pipeline
          </Button>
        </footer>
      </div>
    </div>,
    document.body,
  )
}

function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="rounded border border-zinc-200 bg-zinc-50 px-1 font-mono text-[10px] text-zinc-600">
      {children}
    </kbd>
  )
}
