import type { ComponentType } from 'react'

import { MaskEditorModal } from './mask-editor/MaskEditorModal'
import type { EditorProps } from './types'

/**
 * Interaction kind (declared by the plugin as `interaction_kind`) -> browser editor.
 * Adding a new kind of human-in-the-loop node = one backend plugin + one entry here.
 */
export const editorRegistry: Record<string, ComponentType<EditorProps>> = {
  mask_editor: MaskEditorModal,
}
