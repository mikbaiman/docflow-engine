import type { PortTypeSchema } from '@/types/plugin'

export type PortTypeMap = Record<string, PortTypeSchema>

/** Same rule as the backend: an output may feed an input of the same type or any ancestor. */
export function isCompatible(outputType: string, inputType: string, types: PortTypeMap): boolean {
  const seen = new Set<string>()
  let current: string | null | undefined = outputType
  while (current && !seen.has(current)) {
    if (current === inputType) return true
    seen.add(current)
    current = types[current]?.parent
  }
  return false
}

const FALLBACK_COLORS = ['#0ea5e9', '#84cc16', '#ec4899', '#14b8a6', '#f97316', '#6366f1']

export function portColor(type: string, types: PortTypeMap): string {
  const known = types[type]?.color
  if (known) return known
  let hash = 0
  for (const ch of type) hash = (hash * 31 + ch.charCodeAt(0)) | 0
  return FALLBACK_COLORS[Math.abs(hash) % FALLBACK_COLORS.length] ?? '#64748b'
}

/** Whether the backend can render an image preview for values of this port type. */
export const isPreviewable = (type: string, types: PortTypeMap) =>
  types[type]?.previewable ?? false
