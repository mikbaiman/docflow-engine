import { Brush, Check, CircleAlert, CircleDashed, Loader2, SkipForward, Zap } from 'lucide-react'

import { cn } from '@/lib/cn'
import type { NodeStatus } from '@/types/run'

const STYLES: Record<NodeStatus, { label: string; className: string; Icon: typeof Check }> = {
  pending: { label: 'Pending', className: 'bg-zinc-100 text-zinc-500', Icon: CircleDashed },
  running: { label: 'Running', className: 'bg-blue-50 text-blue-600', Icon: Loader2 },
  done: { label: 'Done', className: 'bg-emerald-50 text-emerald-700', Icon: Check },
  cached: { label: 'Cached', className: 'bg-sky-50 text-sky-700', Icon: Zap },
  skipped: { label: 'Skipped', className: 'bg-amber-50 text-amber-700', Icon: SkipForward },
  failed: { label: 'Failed', className: 'bg-red-50 text-red-600', Icon: CircleAlert },
  awaiting_user_input: {
    label: 'Needs input',
    className: 'bg-violet-100 text-violet-700',
    Icon: Brush,
  },
}

export function StatusBadge({
  status,
  label,
  className,
}: {
  status: NodeStatus
  label?: string
  className?: string
}) {
  const { label: defaultLabel, className: tone, Icon } = STYLES[status]
  return (
    <span
      className={cn(
        'inline-flex h-5 items-center gap-1 rounded-full px-1.5 text-[10px] font-semibold tracking-wide uppercase',
        tone,
        className,
      )}
    >
      <Icon className={cn('size-3', status === 'running' && 'animate-spin')} strokeWidth={2.5} />
      {label ?? defaultLabel}
    </span>
  )
}
