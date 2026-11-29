import { useEffect } from "react"
import { useLocation, useNavigate } from "react-router-dom"
import { nextOverlayParams, OVERLAY_OPENED_KEY } from "@/features/overlays/overlayParams"
import { useSetupStore } from "./setupStore"
import { shouldAutoOpen } from "./setupLogic"

/**
 * Startseite: Status der ersten Einrichtung laden und den Assistenten (`?section=setup`) für Admins von selbst
 * öffnen, solange kein Sprachmodell eingerichtet ist und nicht übersprungen wurde (E6). Pro Sitzung nur einmal,
 * damit Schließen per X nicht sofort wieder öffnet. Bewusst ohne useOverlay/Register: die Startseite soll die
 * Fenster-Lader nicht mitziehen, das Fenster kommt lazy über den OverlaySlot.
 */
export function useSetupAutoOpen(): void {
  const status = useSetupStore((s) => s.status)
  const autoOpened = useSetupStore((s) => s.autoOpened)
  const load = useSetupStore((s) => s.load)
  const markAutoOpened = useSetupStore((s) => s.markAutoOpened)
  const location = useLocation()
  const navigate = useNavigate()

  useEffect(() => { void load() }, [load])

  useEffect(() => {
    const current = new URLSearchParams(location.search)
    if (current.get("section") || !shouldAutoOpen(status, autoOpened)) return
    markAutoOpened()
    navigate({ pathname: location.pathname, search: `?${nextOverlayParams(current, "setup")}`, hash: location.hash },
      { state: { ...(location.state as object | null), [OVERLAY_OPENED_KEY]: true } })
  }, [status, autoOpened, location, navigate, markAutoOpened])
}
