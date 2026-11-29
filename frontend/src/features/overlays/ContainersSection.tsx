import { useSearchParams } from "react-router-dom"
import { ContainersOverlay } from "@/features/cockpit/admin/ContainersOverlay"

/**
 * Container-Fenster mit Detailauswahl über `?container=<id>` (wie bisher im Admin-Cockpit).
 * Hülle, damit das Register für jedes Fenster dieselbe Schnittstelle `{ onClose }` hat.
 */
export function ContainersSection({ onClose }: { onClose: () => void }) {
  const [params, setParams] = useSearchParams()
  const select = (containerId: string | null) => {
    const next = new URLSearchParams(params)
    next.set("section", "containers")
    if (containerId) next.set("container", containerId)
    else next.delete("container")
    setParams(next, { replace: true })
  }
  return <ContainersOverlay onClose={onClose} selectedContainerId={params.get("container")} onSelectContainer={select} />
}
