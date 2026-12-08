import { DynamicIcon, iconNames, type IconName } from 'lucide-react/dynamic'

import { cn } from '@/lib/cn'

const known = new Set<string>(iconNames)

/** Renders the lucide icon a plugin names in its manifest (falls back to a box). */
export function PluginIcon({ name, className }: { name: string; className?: string }) {
  const icon = (known.has(name) ? name : 'box') as IconName
  return <DynamicIcon name={icon} className={cn('size-4', className)} strokeWidth={1.75} />
}
