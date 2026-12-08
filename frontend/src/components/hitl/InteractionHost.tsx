import { AlertTriangle } from 'lucide-react'

import { Modal } from '@/components/ui/Modal'
import { useCatalogStore } from '@/store/catalogStore'
import { usePipelineStore } from '@/store/pipelineStore'
import { awaitingTargets, useRunStore } from '@/store/runStore'

import { editorRegistry } from './editorRegistry'

/** Renders the editor for the (document, node) pair the user chose to review. */
export function InteractionHost() {
  const target = useRunStore((s) => s.editor)
  const run = useRunStore((s) => s.run)
  const submitting = useRunStore((s) => s.submitting)
  const submitInput = useRunStore((s) => s.submitInput)
  const openEditor = useRunStore((s) => s.openEditor)
  const closeEditor = useRunStore((s) => s.closeEditor)
  const node = usePipelineStore((s) => s.nodes.find((n) => n.id === target?.nodeId))
  const plugins = useCatalogStore((s) => s.plugins)

  if (!target || !run) return null
  const item = run.items[target.itemIndex]
  const request = item?.nodes[target.nodeId]?.interaction
  if (!item || !request || item.nodes[target.nodeId]?.status !== 'awaiting_user_input') return null

  const queue = awaitingTargets(run).filter((t) => t.nodeId === target.nodeId)
  const title =
    (node && plugins[node.data.pluginId]?.name) ??
    run.pipeline.nodes.find((n) => n.id === target.nodeId)?.plugin ??
    target.nodeId
  const Editor = editorRegistry[request.kind]

  if (!Editor) {
    return (
      <Modal open onClose={closeEditor} title={title} subtitle={item.filename}>
        <p className="flex items-center gap-2 p-6 text-sm text-zinc-600">
          <AlertTriangle className="size-4 text-amber-500" />
          No browser editor is registered for interaction kind “{request.kind}”.
        </p>
      </Modal>
    )
  }

  return (
    <Editor
      key={`${target.nodeId}:${target.itemIndex}`}
      target={target}
      request={request}
      title={title}
      filename={item.filename}
      queue={{
        index: Math.max(0, queue.findIndex((t) => t.itemIndex === target.itemIndex)),
        total: queue.length,
      }}
      submitting={submitting}
      onClose={closeEditor}
      onSubmit={(fields) => {
        void submitInput(target, fields)
          .then((next) => (next ? openEditor(next) : closeEditor()))
          .catch(() => undefined) // error is shown in the top bar
      }}
    />
  )
}
