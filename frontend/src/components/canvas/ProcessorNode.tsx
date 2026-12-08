import { useConnection, type ConnectionState, type InternalNode, type NodeProps } from '@xyflow/react'
import { AlertTriangle } from 'lucide-react'
import { memo, useMemo } from 'react'

import { PluginIcon } from '@/components/ui/PluginIcon'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { cn } from '@/lib/cn'
import { isCompatible, isPreviewable, portColor } from '@/lib/ports'
import { describeFields, isVisible } from '@/lib/schema'
import { api } from '@/services/api'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'
import { useRunStore } from '@/store/runStore'
import type { ProcessorNode as ProcessorNodeType } from '@/types/pipeline'

import { PortHandle, type HandleHint } from './PortHandle'

/** "nodeId|handleId|source" of the handle a wire is being dragged from, or null. */
const connectionKey = (c: ConnectionState<InternalNode>) =>
  c.inProgress ? `${c.fromNode.id}|${c.fromHandle.id ?? ''}|${c.fromHandle.type}` : null

function formatValue(v: unknown): string {
  if (typeof v === 'number') return Number.isInteger(v) ? String(v) : v.toFixed(2)
  if (typeof v === 'boolean') return v ? 'on' : 'off'
  return String(v)
}

function ProcessorNodeComponent({ id, data, selected }: NodeProps<ProcessorNodeType>) {
  const manifest = useCatalogStore((s) => s.plugins[data.pluginId])
  const portTypes = useCatalogStore((s) => s.portTypes)
  const issueCount = usePipelineStore((s) => s.issues.filter((i) => i.node_id === id).length)
  const connected = usePipelineStore((s) =>
    s.edges
      .filter((e) => e.source === id || e.target === id)
      .map((e) => (e.source === id ? `out:${e.sourceHandle}` : `in:${e.targetHandle}`))
      .join(','),
  )
  const summary = useRunStore((s) => s.run?.node_summary[id])
  const firstOutputs = useRunStore((s) => s.run?.items[0]?.nodes[id]?.outputs)
  const openViewer = useRunStore((s) => s.openViewer)
  const openEditor = useRunStore((s) => s.openEditor)
  const firstAwaiting = useRunStore(
    (s) => s.run?.items.findIndex((it) => it.nodes[id]?.status === 'awaiting_user_input') ?? -1,
  )
  const dragging = useConnection(connectionKey)

  const fromType = useMemo(() => {
    if (!dragging) return null
    const [nodeId, handleId, kind] = dragging.split('|')
    const node = usePipelineStore.getState().nodes.find((n) => n.id === nodeId)
    const plugin = node && useCatalogStore.getState().plugins[node.data.pluginId]
    const ports = kind === 'source' ? plugin?.outputs : plugin?.inputs
    const type = ports?.find((p) => p.name === handleId)?.type
    return type ? { nodeId, kind, type } : null
  }, [dragging])

  const configSummary = useMemo(() => {
    if (!manifest) return []
    const fields = describeFields(manifest.config_schema)
    const values = Object.fromEntries(
      fields.map((f) => [f.key, data.config[f.key] ?? f.defaultValue]),
    )
    return fields
      .filter((f) => f.kind !== 'unsupported' && isVisible(f, values))
      .slice(0, 3)
      .map((f) => ({ key: f.key, label: f.label, value: formatValue(values[f.key]) }))
  }, [manifest, data.config])

  if (!manifest) {
    return (
      <div className="w-56 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
        <div className="flex items-center gap-1.5 font-semibold">
          <AlertTriangle className="size-3.5" /> Missing plugin
        </div>
        <code className="mt-1 block text-[11px]">{data.pluginId}</code>
      </div>
    )
  }

  const hintFor = (kind: 'input' | 'output', type: string): HandleHint => {
    if (!fromType) return 'idle'
    if (fromType.nodeId === id) return 'incompatible'
    if (fromType.kind === 'source') {
      return kind === 'input' && isCompatible(fromType.type, type, portTypes)
        ? 'compatible'
        : 'incompatible'
    }
    return kind === 'output' && isCompatible(type, fromType.type, portTypes)
      ? 'compatible'
      : 'incompatible'
  }

  const previewPort = manifest.outputs.find(
    (p) => isPreviewable(p.type, portTypes) && firstOutputs?.[p.name],
  )
  const preview = previewPort && firstOutputs?.[previewPort.name]
  const accent = portColor(manifest.outputs[0]?.type ?? '', portTypes)
  const progress = summary && summary.total ? (summary.done / summary.total) * 100 : 0
  const connectedSet = new Set(connected.split(','))

  return (
    <div
      className={cn(
        'group w-60 overflow-hidden rounded-xl border bg-white shadow-sm transition-[box-shadow,border-color]',
        summary?.status === 'awaiting_user_input' && 'border-violet-300 ring-4 ring-violet-500/10',
        selected
          ? 'border-zinc-900 shadow-md ring-4 ring-zinc-900/5'
          : 'border-zinc-200 hover:border-zinc-300 hover:shadow',
        issueCount > 0 && !selected && 'border-red-300',
        summary?.status === 'running' && 'border-blue-300',
      )}
    >
      <header className="flex items-center gap-2.5 px-3 pt-3 pb-2">
        <span
          className="flex size-7 shrink-0 items-center justify-center rounded-lg"
          style={{ background: `${accent}14`, color: accent }}
        >
          <PluginIcon name={manifest.icon} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] leading-tight font-semibold text-zinc-900">
            {manifest.name}
          </div>
          <div className="truncate text-[10px] tracking-wide text-zinc-400 uppercase">
            {manifest.category}
            {manifest.interactive && <span className="ml-1 text-violet-500">· interactive</span>}
          </div>
        </div>
        {issueCount > 0 && (
          <span title={`${issueCount} issue(s)`} className="text-red-500">
            <AlertTriangle className="size-4" />
          </span>
        )}
        {summary?.status === 'awaiting_user_input' ? (
          <button
            type="button"
            className="nodrag rounded-full transition hover:brightness-95"
            title="Open the editor for the next document"
            onClick={() => firstAwaiting >= 0 && openEditor({ nodeId: id, itemIndex: firstAwaiting })}
          >
            <StatusBadge status="awaiting_user_input" label={`Review ${summary.awaiting}`} />
          </button>
        ) : summary && summary.status !== 'pending' && (
          <StatusBadge
            status={summary.status}
            label={summary.total > 1 && summary.status === 'running' ? `${summary.done}/${summary.total}` : undefined}
          />
        )}
      </header>

      <div className="py-1">
        {manifest.inputs.map((p) => (
          <PortHandle
            key={`in-${p.name}`}
            port={p}
            kind="input"
            color={portColor(p.type, portTypes)}
            typeLabel={portTypes[p.type]?.label ?? p.type}
            hint={hintFor('input', p.type)}
            connected={connectedSet.has(`in:${p.name}`)}
          />
        ))}
        {manifest.outputs.map((p) => (
          <PortHandle
            key={`out-${p.name}`}
            port={p}
            kind="output"
            color={portColor(p.type, portTypes)}
            typeLabel={portTypes[p.type]?.label ?? p.type}
            hint={hintFor('output', p.type)}
            connected={connectedSet.has(`out:${p.name}`)}
          />
        ))}
      </div>

      {configSummary.length > 0 && (
        <dl className="mx-3 mb-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 rounded-lg bg-zinc-50 px-2.5 py-1.5 text-[11px]">
          {configSummary.map((c) => (
            <div key={c.key} className="contents">
              <dt className="truncate text-zinc-400">{c.label}</dt>
              <dd className="truncate text-right font-mono text-zinc-700">{c.value}</dd>
            </div>
          ))}
        </dl>
      )}

      {preview && previewPort && (
        <button
          type="button"
          className="nodrag checkerboard mx-3 mb-3 block h-28 w-[calc(100%-1.5rem)] overflow-hidden rounded-lg ring-1 ring-zinc-200 transition hover:ring-zinc-400"
          onClick={() => openViewer({ nodeId: id, port: previewPort.name, itemIndex: 0 })}
          title="Open output viewer"
        >
          <img
            src={api.previewUrl(preview.id, 256)}
            alt={`${manifest.name} output`}
            className="h-full w-full object-contain"
            draggable={false}
          />
        </button>
      )}

      {summary && summary.total > 0 && (
        <div className="h-0.5 w-full bg-zinc-100">
          <div
            className={cn(
              'h-full transition-[width] duration-300',
              summary.failed ? 'bg-red-500' : summary.status === 'cached' ? 'bg-sky-500' : 'bg-emerald-500',
            )}
            style={{ width: `${progress}%` }}
          />
        </div>
      )}
    </div>
  )
}

export const ProcessorNode = memo(ProcessorNodeComponent)
