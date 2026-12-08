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

interface RunState {
  batch: Batch | null
  uploading: boolean
  uploadError: string | null
  run: Run | null
  starting: boolean
  runError: string | null
  viewer: ViewerTarget | null

  upload: (files: File[]) => Promise<void>
  loadSampleBatch: () => Promise<void>
  clearBatch: () => void
  startRun: (pipeline: PipelineSpec) => Promise<void>
  setRun: (run: Run) => void
  openViewer: (target: ViewerTarget) => void
  closeViewer: () => void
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

      startRun: async (pipeline) => {
        const batch = get().batch
        if (!batch || isActive(get().run)) return
        set({ starting: true, runError: null })
        try {
          set({ run: await api.startRun(pipeline, batch.id) })
        } catch (err) {
          set({ runError: message(err) })
        } finally {
          set({ starting: false })
        }
      },
      setRun: (run) => set({ run }),
      openViewer: (viewer) => set({ viewer }),
      closeViewer: () => set({ viewer: null }),
    }),
    { name: 'docflow.run.v1', partialize: (s) => ({ batch: s.batch, run: s.run }) },
  ),
)
