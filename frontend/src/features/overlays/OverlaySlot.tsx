import { lazy, Suspense } from "react"
import { useSearchParams } from "react-router-dom"

// Host und Register (19 dynamische Importe) erst laden, wenn wirklich ein Fenster
// angefragt ist – sonst lägen sie im Start-Bundle (Budget, Review-Welle 1 B).
const OverlayHost = lazy(() => import("./OverlayHost").then((m) => ({ default: m.OverlayHost })))

/** Platz für Bereichsfenster im Layout: rendert den OverlayHost nur bei `?section=…`. */
export function OverlaySlot() {
  const [params] = useSearchParams()
  if (!params.get("section")) return null
  return (
    <Suspense fallback={null}>
      <OverlayHost />
    </Suspense>
  )
}
