import { create } from 'zustand'
import { persist } from 'zustand/middleware'

import { api } from '@/services/api'
import type { PipelineSpec } from '@/types/pipeline'
import type { Batch, Run } from '@/types/run'

export interface ViewerTarget {
  nodeId: string
  port: string
  itemIndex: number
}

/** A (document, node) pair paused for human input. */
export interface EditorTarget {
  nodeId: string
  itemIndex: number
}

interface RunState {
  batch: Batch | null
  uploading: boolean
  uploadError: string | null
  run: Run | null
  starting: boolean
  runError: string | null
  viewer: ViewerTarget | null
  editor: EditorTarget | null
  submitting: boolean

  upload: (files: File[]) => Promise<void>
  loadSampleBatch: () => Promise<void>
  clearBatch: () => void
  /** `useBatch=false` for pipelines whose source node provides the batch (IIIF). */
  startRun: (pipeline: PipelineSpec, useBatch?: boolean) => Promise<void>
  setRun: (run: Run) => void
  openViewer: (target: ViewerTarget) => void
  closeViewer: () => void
  openEditor: (target: EditorTarget) => void
  closeEditor: () => void
  /** Send the editor result; resolves with the next paused item of the same node (or null). */
  submitInput: (target: EditorTarget, fields: Record<string, Blob>) => Promise<EditorTarget | null>
}

/** All (document, node) pairs currently waiting for the user, in batch order. */
export function awaitingTargets(run: Run | null): EditorTarget[] {
  if (!run) return []
  return run.items.flatMap((item, itemIndex) =>
    run.order
      .filter((nodeId) => item.nodes[nodeId]?.status === 'awaiting_user_input')
      .map((nodeId) => ({ nodeId, itemIndex })),
  )
}

const message = (err: unknown) => (err instanceof Error ? err.message : String(err))

export const isActive = (run: Run | null) => run?.status === 'queued' || run?.status === 'running'

export const useRunStore = create<RunState>()(
  persist(
    (set, get) => ({
      batch: null,
      uploading: false,
      uploadError: null,
      run: null,
      starting: false,
      runError: null,
      viewer: null,
      editor: null,
      submitting: false,

      upload: async (files) => {
        if (!files.length) return
        set({ uploading: true, uploadError: null })
        try {
          set({ batch: await api.uploadBatch(files), run: null })
        } catch (err) {
          set({ uploadError: message(err) })
        } finally {
          set({ uploading: false })
        }
      },
      loadSampleBatch: async () => {
        set({ uploading: true, uploadError: null })
        try {
          set({ batch: await api.createSampleBatch(), run: null })
        } catch (err) {
          set({ uploadError: message(err) })
        } finally {
          set({ uploading: false })
        }
      },
      clearBatch: () => set({ batch: null, run: null, viewer: null }),

      startRun: async (pipeline, useBatch = true) => {
        const batch = get().batch
        if ((useBatch && !batch) || isActive(get().run)) return
        set({ starting: true, runError: null, editor: null, viewer: null })
        try {
          set({ run: await api.startRun(pipeline, useBatch ? (batch?.id ?? null) : null) })
        } catch (err) {
          set({ runError: message(err) })
        } finally {
          set({ starting: false })
        }
      },
      setRun: (run) => set({ run }),
      openViewer: (viewer) => set({ viewer }),
      closeViewer: () => set({ viewer: null }),
      openEditor: (editor) => set({ editor, viewer: null }),
      closeEditor: () => set({ editor: null }),
      submitInput: async (target, fields) => {
        const run = get().run
        const item = run?.items[target.itemIndex]
        if (!run || !item) return null
        set({ submitting: true, runError: null })
        try {
          const updated = await api.submitInput(run.id, item.item_id, target.nodeId, fields)
          set({ run: updated })
          return (
            awaitingTargets(updated).find(
              (t) => t.nodeId === target.nodeId && t.itemIndex !== target.itemIndex,
            ) ?? null
          )
        } catch (err) {
          set({ runError: message(err) })
          throw err
        } finally {
          set({ submitting: false })
        }
      },
    }),
    { name: 'docflow.run.v1', partialize: (s) => ({ batch: s.batch, run: s.run }) },
  ),
)
