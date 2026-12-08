import { useCallback, useEffect, useRef, useState, type PointerEvent, type RefObject } from 'react'

export type Tool = 'brush' | 'eraser' | 'pan'

export interface View {
  x: number
  y: number
  scale: number
}

const MAX_UNDO = 12
const MIN_SCALE = 0.05
const MAX_SCALE = 16

function hexToRgb(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.replace('#', ''), 16)
  return Number.isNaN(n) ? [245, 158, 11] : [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

function loadImage(url: string): Promise<HTMLImageElement> {
  const img = new Image()
  img.src = url
  return img.decode().then(() => img)
}

/**
 * State + pointer logic of the mask editor.
 *
 * The mask lives in a <canvas> at the image's native resolution: painted pixels are opaque
 * (in the overlay colour), background pixels are transparent. Exported as an RGBA PNG, which
 * the backend turns back into class ids (alpha > 127 = foreground).
 */
export function useMaskCanvas({
  imageUrl,
  maskUrl,
  color,
  viewportRef,
  canvasRef,
}: {
  imageUrl: string
  maskUrl: string | null
  color: string
  viewportRef: RefObject<HTMLDivElement | null>
  canvasRef: RefObject<HTMLCanvasElement | null>
}) {
  const [size, setSize] = useState<{ w: number; h: number } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [view, setViewState] = useState<View>({ x: 0, y: 0, scale: 1 })
  const [tool, setTool] = useState<Tool>('brush')
  const [brushSize, setBrushSize] = useState(24)
  const [undoCount, setUndoCount] = useState(0)

  const viewRef = useRef(view)
  const initialRef = useRef<ImageData | null>(null)
  const maskImgRef = useRef<HTMLImageElement | null>(null)
  const undoRef = useRef<ImageData[]>([])
  const strokeRef = useRef<{ x: number; y: number } | null>(null)
  const panRef = useRef<{ sx: number; sy: number; ox: number; oy: number } | null>(null)
  const spaceRef = useRef(false)
  const rgb = hexToRgb(color)

  const setView = useCallback((next: View) => {
    viewRef.current = next
    setViewState(next)
  }, [])

  const ctx = () => canvasRef.current?.getContext('2d', { willReadFrequently: true }) ?? null

  // ---- load background + initial mask ------------------------------------------------
  useEffect(() => {
    let cancelled = false
    Promise.all([loadImage(imageUrl), maskUrl ? loadImage(maskUrl) : Promise.resolve(null)])
      .then(([img, mask]) => {
        if (cancelled) return
        maskImgRef.current = mask
        setSize({ w: img.naturalWidth, h: img.naturalHeight })
      })
      .catch(() => !cancelled && setError('Could not load the page or mask.'))
    return () => {
      cancelled = true
    }
  }, [imageUrl, maskUrl])

  const fit = useCallback(() => {
    const vp = viewportRef.current
    if (!vp || !size) return
    const scale = Math.min((vp.clientWidth - 48) / size.w, (vp.clientHeight - 48) / size.h, 4)
    setView({
      scale,
      x: (vp.clientWidth - size.w * scale) / 2,
      y: (vp.clientHeight - size.h * scale) / 2,
    })
  }, [size, viewportRef, setView])

  // Once the canvas exists at native size: convert class-id mask -> coloured alpha mask.
  useEffect(() => {
    const canvas = canvasRef.current
    const c = ctx()
    if (!size || !canvas || !c) return
    canvas.width = size.w
    canvas.height = size.h
    const out = c.createImageData(size.w, size.h)
    const mask = maskImgRef.current
    if (mask) {
      const tmp = document.createElement('canvas')
      tmp.width = size.w
      tmp.height = size.h
      const t = tmp.getContext('2d', { willReadFrequently: true })!
      t.drawImage(mask, 0, 0, size.w, size.h)
      const src = t.getImageData(0, 0, size.w, size.h).data
      for (let i = 0; i < src.length; i += 4) {
        if ((src[i] ?? 0) > 0) {
          out.data[i] = rgb[0]
          out.data[i + 1] = rgb[1]
          out.data[i + 2] = rgb[2]
          out.data[i + 3] = 255
        }
      }
    }
    c.putImageData(out, 0, 0)
    initialRef.current = out
    fit()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- run once per loaded image
  }, [size])

  // ---- editing primitives -------------------------------------------------------------
  const pushUndo = () => {
    const c = ctx()
    if (!c || !size) return
    undoRef.current.push(c.getImageData(0, 0, size.w, size.h))
    if (undoRef.current.length > MAX_UNDO) undoRef.current.shift()
    setUndoCount(undoRef.current.length)
  }

  const undo = useCallback(() => {
    const snapshot = undoRef.current.pop()
    if (snapshot) ctx()?.putImageData(snapshot, 0, 0)
    setUndoCount(undoRef.current.length)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const replaceWith = (data: ImageData | null) => {
    const c = ctx()
    if (!c || !size) return
    pushUndo()
    if (data) c.putImageData(data, 0, 0)
    else c.clearRect(0, 0, size.w, size.h)
  }

  const paint = (from: { x: number; y: number }, to: { x: number; y: number }) => {
    const c = ctx()
    if (!c) return
    c.globalCompositeOperation = tool === 'eraser' ? 'destination-out' : 'source-over'
    c.strokeStyle = c.fillStyle = `rgb(${rgb.join(',')})`
    c.lineWidth = brushSize
    c.lineCap = 'round'
    c.lineJoin = 'round'
    c.beginPath()
    if (from.x === to.x && from.y === to.y) {
      c.arc(to.x, to.y, brushSize / 2, 0, Math.PI * 2)
      c.fill()
    } else {
      c.moveTo(from.x, from.y)
      c.lineTo(to.x, to.y)
      c.stroke()
    }
  }

  const toImage = (e: PointerEvent) => {
    const rect = viewportRef.current!.getBoundingClientRect()
    const v = viewRef.current
    return { x: (e.clientX - rect.left - v.x) / v.scale, y: (e.clientY - rect.top - v.y) / v.scale }
  }

  // ---- pointer handlers ---------------------------------------------------------------
  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    try {
      e.currentTarget.setPointerCapture(e.pointerId)
    } catch {
      /* pointer already released (e.g. synthetic events) - painting still works */
    }
    if (tool === 'pan' || spaceRef.current || e.button === 1) {
      const v = viewRef.current
      panRef.current = { sx: e.clientX, sy: e.clientY, ox: v.x, oy: v.y }
      return
    }
    if (e.button !== 0) return
    pushUndo()
    const p = toImage(e)
    strokeRef.current = p
    paint(p, p)
  }

  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    const pan = panRef.current
    if (pan) {
      setView({ ...viewRef.current, x: pan.ox + e.clientX - pan.sx, y: pan.oy + e.clientY - pan.sy })
      return
    }
    const last = strokeRef.current
    if (last) {
      const p = toImage(e)
      paint(last, p)
      strokeRef.current = p
    }
  }

  const onPointerUp = () => {
    strokeRef.current = null
    panRef.current = null
  }

  // Wheel zoom around the cursor (non-passive listener so we can preventDefault).
  useEffect(() => {
    const vp = viewportRef.current
    if (!vp) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const rect = vp.getBoundingClientRect()
      const v = viewRef.current
      const scale = Math.min(MAX_SCALE, Math.max(MIN_SCALE, v.scale * Math.exp(-e.deltaY * 0.0015)))
      const px = e.clientX - rect.left
      const py = e.clientY - rect.top
      setView({
        scale,
        x: px - ((px - v.x) / v.scale) * scale,
        y: py - ((py - v.y) / v.scale) * scale,
      })
    }
    vp.addEventListener('wheel', onWheel, { passive: false })
    return () => vp.removeEventListener('wheel', onWheel)
  }, [viewportRef, setView])

  const zoomBy = (factor: number) => {
    const vp = viewportRef.current
    if (!vp) return
    const v = viewRef.current
    const scale = Math.min(MAX_SCALE, Math.max(MIN_SCALE, v.scale * factor))
    const cx = vp.clientWidth / 2
    const cy = vp.clientHeight / 2
    setView({ scale, x: cx - ((cx - v.x) / v.scale) * scale, y: cy - ((cy - v.y) / v.scale) * scale })
  }

  const exportPng = () =>
    new Promise<Blob>((resolve, reject) =>
      canvasRef.current?.toBlob(
        (blob) => (blob ? resolve(blob) : reject(new Error('export failed'))),
        'image/png',
      ),
    )

  return {
    size,
    error,
    view,
    tool,
    setTool,
    brushSize,
    setBrushSize,
    canUndo: undoCount > 0,
    undo,
    reset: () => replaceWith(initialRef.current),
    clear: () => replaceWith(null),
    fit,
    zoomBy,
    spaceRef,
    exportPng,
    handlers: { onPointerDown, onPointerMove, onPointerUp, onPointerCancel: onPointerUp },
  }
}
