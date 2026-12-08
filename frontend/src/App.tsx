import { ReactFlowProvider } from '@xyflow/react'
import { Loader2, ServerCrash } from 'lucide-react'

import { ArtifactViewer } from '@/components/batch/ArtifactViewer'
import { InteractionHost } from '@/components/hitl/InteractionHost'
import { BatchPanel } from '@/components/batch/BatchPanel'
import { PipelineCanvas } from '@/components/canvas/PipelineCanvas'
import { NodeInspector } from '@/components/inspector/NodeInspector'
import { SidePanel } from '@/components/layout/SidePanel'
import { TopBar } from '@/components/layout/TopBar'
import { NodePalette } from '@/components/sidebar/NodePalette'
import { Button } from '@/components/ui/Button'
import { usePipelineValidation } from '@/hooks/usePipelineValidation'
import { usePluginCatalog } from '@/hooks/usePluginCatalog'
import { useRunPolling } from '@/hooks/useRunPolling'
import { useCatalogStore } from '@/store/catalogStore'

function CatalogGate({ children }: { children: React.ReactNode }) {
  const status = useCatalogStore((s) => s.status)
  const error = useCatalogStore((s) => s.error)
  const load = useCatalogStore((s) => s.load)
  if (status === 'error') {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 text-center">
        <ServerCrash className="size-8 text-zinc-400" strokeWidth={1.5} />
        <p className="text-sm font-medium text-zinc-700">{error}</p>
        <Button onClick={() => void load()}>Retry</Button>
      </div>
    )
  }
  if (status !== 'ready') {
    return (
      <div className="flex h-full items-center justify-center">
        <Loader2 className="size-5 animate-spin text-zinc-400" />
      </div>
    )
  }
  return children
}

export default function App() {
  usePluginCatalog()
  usePipelineValidation()
  useRunPolling()

  return (
    <ReactFlowProvider>
      <div className="flex h-full flex-col">
        <TopBar />
        <CatalogGate>
          <main className="flex min-h-0 flex-1">
            <SidePanel side="left" width="w-64">
              <NodePalette />
              <BatchPanel />
            </SidePanel>
            <div className="min-w-0 flex-1">
              <PipelineCanvas />
            </div>
            <SidePanel side="right" width="w-80">
              <NodeInspector />
            </SidePanel>
          </main>
        </CatalogGate>
        <ArtifactViewer />
        <InteractionHost />
      </div>
    </ReactFlowProvider>
  )
}
