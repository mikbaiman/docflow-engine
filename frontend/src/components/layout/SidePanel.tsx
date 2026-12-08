import { PanelLeftClose, PanelLeftOpen, PanelRightClose, PanelRightOpen } from 'lucide-react'
import { useState, type ReactNode } from 'react'

import { cn } from '@/lib/cn'

/** Collapsible sidebar shell used for both the palette (left) and inspector (right). */
export function SidePanel({
  side,
  width,
  children,
}: {
  side: 'left' | 'right'
  width: string
  children: ReactNode
}) {
  const [open, setOpen] = useState(true)
  const Icon =
    side === 'left' ? (open ? PanelLeftClose : PanelLeftOpen) : open ? PanelRightClose : PanelRightOpen
  return (
    <aside
      className={cn(
        'relative flex shrink-0 flex-col bg-zinc-50/80 transition-[width] duration-200',
        side === 'left' ? 'border-r' : 'border-l',
        'border-zinc-200/70',
        open ? width : 'w-0',
      )}
    >
      <button
        type="button"
        onClick={() => setOpen(!open)}
        title={open ? 'Collapse panel' : 'Expand panel'}
        className={cn(
          'absolute top-3 z-10 flex size-6 items-center justify-center rounded-md border border-zinc-200 bg-white text-zinc-500 shadow-xs hover:text-zinc-900',
          side === 'left' ? '-right-3 translate-x-full' : '-left-3 -translate-x-full',
          open && 'opacity-0 hover:opacity-100 focus:opacity-100',
        )}
      >
        <Icon className="size-3.5" />
      </button>
      <div className={cn('flex min-h-0 flex-1 flex-col overflow-hidden', !open && 'invisible')}>
        {children}
      </div>
    </aside>
  )
}
