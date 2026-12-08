import { RotateCcw } from 'lucide-react'
import type { ReactNode } from 'react'

interface FieldShellProps {
  id: string
  label: string
  description?: string
  modified: boolean
  onReset: () => void
  trailing?: ReactNode
  children: ReactNode
}

/** Shared label row (with modified dot + reset-to-default) wrapping every config control. */
export function FieldShell({
  id,
  label,
  description,
  modified,
  onReset,
  trailing,
  children,
}: FieldShellProps) {
  return (
    <div className="group/field space-y-1.5">
      <div className="flex items-center gap-1.5">
        <label htmlFor={id} className="text-xs font-medium text-zinc-700">
          {label}
        </label>
        {modified && <span className="size-1.5 rounded-full bg-indigo-500" title="Modified" />}
        <div className="flex-1" />
        {trailing}
        <button
          type="button"
          onClick={onReset}
          disabled={!modified}
          title="Reset to default"
          className="rounded p-0.5 text-zinc-400 opacity-0 transition group-hover/field:opacity-100 hover:bg-zinc-100 hover:text-zinc-700 disabled:invisible"
        >
          <RotateCcw className="size-3" />
        </button>
      </div>
      {children}
      {description && <p className="text-[11px] leading-snug text-zinc-400">{description}</p>}
    </div>
  )
}
