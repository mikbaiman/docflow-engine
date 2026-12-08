import { AlertTriangle, CircleCheck, Info, RotateCcw, Trash2 } from 'lucide-react'
import { useMemo, type ReactNode } from 'react'

import { Button } from '@/components/ui/Button'
import { PluginIcon } from '@/components/ui/PluginIcon'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { portColor } from '@/lib/ports'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'
import { useRunStore } from '@/store/runStore'
import type { PortSchema } from '@/types/plugin'

import { NodeOutputs } from './NodeOutputs'
import { SchemaForm } from './SchemaForm'

function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="border-t border-zinc-100 px-4 py-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-[11px] font-semibold tracking-wider text-zinc-400 uppercase">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  )
}

function PortList({ ports, label }: { ports: PortSchema[]; label: string }) {
  const portTypes = useCatalogStore((s) => s.portTypes)
  if (!ports.length) return null
  return (
    <div className="space-y-1">
      <div className="text-[10px] font-medium text-zinc-400">{label}</div>
      {ports.map((p) => (
        <div key={p.name} className="flex items-center gap-2 text-xs" title={p.description}>
          <span className="size-2 rounded-full" style={{ background: portColor(p.type, portTypes) }} />
          <span className="text-zinc-700">{p.label}</span>
          <span className="ml-auto font-mono text-[10px] text-zinc-400">
            {portTypes[p.type]?.label ?? p.type}
            {p.optional ? ' · optional' : ''}
          </span>
        </div>
      ))}
    </div>
  )
}

function PipelineOverview() {
  const issues = usePipelineStore((s) => s.issues)
  const nodeCount = usePipelineStore((s) => s.nodes.length)
  const select = usePipelineStore((s) => s.select)
  return (
    <div className="flex h-full flex-col">
      <div className="px-4 pt-4 pb-3">
        <h2 className="text-sm font-semibold text-zinc-900">Pipeline</h2>
        <p className="mt-1 text-xs text-zinc-500">
          Select a node to edit its parameters and inspect its outputs.
        </p>
      </div>
      <Section title="Validation">
        {nodeCount === 0 ? (
          <p className="text-xs text-zinc-400">Add nodes to start building.</p>
        ) : issues.length === 0 ? (
          <p className="flex items-center gap-2 text-xs text-emerald-700">
            <CircleCheck className="size-4" /> Pipeline is valid and ready to run.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {issues.map((issue, i) => (
              <li key={i}>
                <button
                  type="button"
                  disabled={!issue.node_id}
                  onClick={() => issue.node_id && select(issue.node_id)}
                  className="flex w-full items-start gap-2 rounded-lg bg-red-50 px-2.5 py-2 text-left text-xs text-red-700 enabled:hover:bg-red-100"
                >
                  <AlertTriangle className="mt-px size-3.5 shrink-0" />
                  {issue.message}
                </button>
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Section title="Tips">
        <ul className="space-y-1.5 text-xs text-zinc-500">
          <li>• Port colours show data types; only compatible ports light up while wiring.</li>
          <li>• Unchanged steps are cached, so tweaking one slider re-runs only what’s downstream.</li>
          <li>• Drop a new plugin in <code className="text-zinc-700">backend/plugins/</code> and hit ↻.</li>
        </ul>
      </Section>
    </div>
  )
}

export function NodeInspector() {
  const selectedId = usePipelineStore((s) => s.selectedNodeId)
  const node = usePipelineStore((s) => s.nodes.find((n) => n.id === s.selectedNodeId))
  const issues = usePipelineStore((s) => s.issues)
  const setConfigValue = usePipelineStore((s) => s.setConfigValue)
  const resetConfig = usePipelineStore((s) => s.resetConfig)
  const removeNode = usePipelineStore((s) => s.removeNode)
  const manifest = useCatalogStore((s) => (node ? s.plugins[node.data.pluginId] : undefined))
  const summary = useRunStore((s) => (selectedId ? s.run?.node_summary[selectedId] : undefined))
  const runItems = useRunStore((s) => s.run?.items)
  const errors = useMemo(
    () =>
      (runItems ?? [])
        .map((item) => ({ file: item.filename, error: selectedId ? item.nodes[selectedId]?.error : null }))
        .filter((e) => e.error && !e.error.startsWith('Skipped')),
    [runItems, selectedId],
  )

  if (!node || !manifest) return <PipelineOverview />

  const nodeIssues = issues.filter((i) => i.node_id === node.id)
  const invalidFields = new Set(nodeIssues.map((i) => i.field).filter((f): f is string => !!f))
  const hasOverrides = Object.keys(node.data.config).length > 0

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-start gap-3 px-4 pt-4 pb-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-zinc-100 text-zinc-700">
          <PluginIcon name={manifest.icon} className="size-[18px]" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h2 className="truncate text-sm font-semibold text-zinc-900">{manifest.name}</h2>
            {summary && <StatusBadge status={summary.status} />}
          </div>
          <p className="text-[11px] text-zinc-400">
            {manifest.category} · v{manifest.version} · <code>{manifest.id}</code>
          </p>
        </div>
        <Button
          variant="danger"
          size="icon"
          className="size-7"
          title="Delete node"
          onClick={() => removeNode(node.id)}
        >
          <Trash2 className="size-3.5" />
        </Button>
      </header>
      <p className="px-4 pb-4 text-xs leading-relaxed text-zinc-500">{manifest.description}</p>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {nodeIssues.length > 0 && (
          <div className="mx-4 mb-4 space-y-1">
            {nodeIssues.map((issue, i) => (
              <p key={i} className="flex gap-2 rounded-lg bg-red-50 px-2.5 py-2 text-xs text-red-700">
                <AlertTriangle className="mt-px size-3.5 shrink-0" /> {issue.message}
              </p>
            ))}
          </div>
        )}

        <Section
          title="Parameters"
          action={
            hasOverrides && (
              <Button variant="ghost" size="sm" onClick={() => resetConfig(node.id)}>
                <RotateCcw className="size-3" /> Reset all
              </Button>
            )
          }
        >
          <SchemaForm
            formId={node.id}
            schema={manifest.config_schema}
            values={node.data.config}
            invalidFields={invalidFields}
            onChange={(key, value) => setConfigValue(node.id, key, value)}
            onReset={(key) => resetConfig(node.id, key)}
          />
        </Section>

        <Section title="Outputs">
          <NodeOutputs nodeId={node.id} manifest={manifest} />
          {errors.length > 0 && (
            <div className="mt-3 space-y-1">
              {errors.map((e) => (
                <p key={e.file} className="rounded-lg bg-red-50 px-2.5 py-2 font-mono text-[11px] text-red-700">
                  <span className="font-sans font-semibold">{e.file}:</span> {e.error}
                </p>
              ))}
            </div>
          )}
        </Section>

        <Section title="Ports">
          <div className="space-y-3">
            <PortList ports={manifest.inputs} label="Inputs" />
            <PortList ports={manifest.outputs} label="Outputs" />
          </div>
        </Section>

        {manifest.execution_mode !== 'local' && (
          <p className="mx-4 mb-4 flex gap-2 rounded-lg bg-violet-50 px-2.5 py-2 text-xs text-violet-700">
            <Info className="size-3.5 shrink-0" /> Execution mode: {manifest.execution_mode}
          </p>
        )}
      </div>
    </div>
  )
}
