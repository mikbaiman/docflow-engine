import { Handle, Position } from '@xyflow/react'

import { cn } from '@/lib/cn'
import type { PortSchema } from '@/types/plugin'

export type HandleHint = 'idle' | 'compatible' | 'incompatible'

interface PortHandleProps {
  port: PortSchema
  kind: 'input' | 'output'
  color: string
  typeLabel: string
  hint: HandleHint
  connected: boolean
}

/** One labelled port row; the coloured dot on the node border is the React Flow handle. */
export function PortHandle({ port, kind, color, typeLabel, hint, connected }: PortHandleProps) {
  const isInput = kind === 'input'
  return (
    <div
      className={cn(
        'relative flex h-6 items-center px-3 text-[11px] transition-opacity',
        isInput ? 'justify-start' : 'justify-end',
        hint === 'incompatible' && 'opacity-30',
      )}
      title={`${port.label} · ${typeLabel}${port.description ? ` — ${port.description}` : ''}`}
    >
      <Handle
        id={port.name}
        type={isInput ? 'target' : 'source'}
        position={isInput ? Position.Left : Position.Right}
        isConnectable={hint !== 'incompatible'}
        style={{
          background: connected || hint === 'compatible' ? color : '#fff',
          borderColor: color,
          boxShadow: hint === 'compatible' ? `0 0 0 4px ${color}33` : undefined,
        }}
        className={cn('border-2!', hint === 'compatible' && 'scale-125')}
      />
      <span className="font-medium text-zinc-600">{port.label}</span>
      {port.optional && <span className="ml-1 text-zinc-300">opt</span>}
    </div>
  )
}
