import { useState } from 'react'

import { cn } from '@/lib/cn'

interface NumberFieldProps {
  id: string
  value: number
  onChange: (value: number) => void
  min?: number
  max?: number
  step: number
  integer: boolean
  slider: boolean
}

const decimals = (step: number) => (String(step).split('.')[1] ?? '').length

/** Slider + numeric input pair (or just the input when the schema has no bounds). */
export function NumberField({ id, value, onChange, min, max, step, integer, slider }: NumberFieldProps) {
  // While the text box is focused we edit a local draft; otherwise it mirrors `value`.
  const [draft, setDraft] = useState<string | null>(null)

  const clamp = (v: number) => {
    let out = v
    if (min !== undefined) out = Math.max(min, out)
    if (max !== undefined) out = Math.min(max, out)
    return integer ? Math.round(out) : Number(out.toFixed(Math.max(decimals(step), 2)))
  }
  const commit = () => {
    if (draft === null) return
    const parsed = Number(draft)
    if (draft.trim() !== '' && !Number.isNaN(parsed)) onChange(clamp(parsed))
    setDraft(null)
  }
  const fill = slider && min !== undefined && max !== undefined && max > min
    ? ((value - min) / (max - min)) * 100
    : 0

  return (
    <div className="flex items-center gap-3">
      {slider && (
        <input
          type="range"
          className="range"
          min={min}
          max={max}
          step={step}
          value={value}
          aria-label={id}
          style={{ ['--fill' as string]: `${fill}%` }}
          onChange={(e) => onChange(clamp(Number(e.target.value)))}
        />
      )}
      <input
        id={id}
        inputMode="decimal"
        value={draft ?? String(value)}
        onFocus={() => setDraft(String(value))}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') commit()
          if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
            e.preventDefault()
            const next = clamp(value + (e.key === 'ArrowUp' ? step : -step))
            onChange(next)
            setDraft(String(next))
          }
        }}
        className={cn(
          'h-8 rounded-lg border border-zinc-200 bg-white px-2 text-right font-mono text-xs shadow-xs tabular-nums',
          'focus:border-zinc-400 focus:outline-none',
          slider ? 'w-16' : 'w-full',
        )}
      />
    </div>
  )
}
