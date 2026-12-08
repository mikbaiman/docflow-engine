import { cn } from '@/lib/cn'

export interface Option<T> {
  value: T
  label: string
}

interface SegmentedControlProps<T extends string | number> {
  value: T
  options: Option<T>[]
  onChange: (value: T) => void
  id?: string
}

/** Compact toggle group for enums with few options (falls back to <select> for many). */
export function SegmentedControl<T extends string | number>({
  value,
  options,
  onChange,
  id,
}: SegmentedControlProps<T>) {
  if (options.length > 4) {
    return (
      <select
        id={id}
        value={String(value)}
        onChange={(e) => {
          const opt = options.find((o) => String(o.value) === e.target.value)
          if (opt) onChange(opt.value)
        }}
        className="h-8 w-full rounded-lg border border-zinc-200 bg-white px-2 text-sm shadow-xs focus:border-zinc-400 focus:outline-none"
      >
        {options.map((o) => (
          <option key={String(o.value)} value={String(o.value)}>
            {o.label}
          </option>
        ))}
      </select>
    )
  }
  return (
    <div id={id} role="radiogroup" className="flex w-full rounded-lg bg-zinc-100 p-0.5">
      {options.map((o) => (
        <button
          key={String(o.value)}
          type="button"
          role="radio"
          aria-checked={o.value === value}
          onClick={() => onChange(o.value)}
          className={cn(
            'h-7 flex-1 rounded-md px-2 text-xs font-medium transition-all',
            o.value === value
              ? 'bg-white text-zinc-900 shadow-sm ring-1 ring-zinc-900/5'
              : 'text-zinc-500 hover:text-zinc-800',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}
