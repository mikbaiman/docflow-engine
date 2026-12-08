import type { EditorTarget } from '@/store/runStore'
import type { InteractionRequest } from '@/types/run'

/** Props every human-in-the-loop editor receives from the InteractionHost. */
export interface EditorProps {
  target: EditorTarget
  request: InteractionRequest
  title: string
  filename: string
  /** Position of this document among the paused items of the same node. */
  queue: { index: number; total: number }
  submitting: boolean
  /** Send the response fields (one Blob per `request.response_ports`). */
  onSubmit: (fields: Record<string, Blob>) => void
  onClose: () => void
}
