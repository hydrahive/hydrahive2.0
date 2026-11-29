import { useEffect } from "react"
import { useLocation, useNavigate } from "react-router-dom"
import { nextOverlayParams, OVERLAY_OPENED_KEY } from "@/features/overlays/overlayParams"
import { useSetupStore } from "./setupStore"
import { shouldAutoOpen, type SetupStatus } from "./setupLogic"

/** Suchteil, mit dem der Assistent geöffnet wird, oder null (schon ein Fenster offen bzw. nicht nötig). */
export function autoOpenSearch(status: SetupStatus | null, autoOpened: boolean, search: string): string | null {
  const current = new URLSearchParams(search)
  if (current.get("section") || !shouldAutoOpen(status, autoOpened)) return null
  return `?${nextOverlayParams(current, "setup")}`
}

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
    const search = autoOpenSearch(status, autoOpened, location.search)
    if (!search) return
    markAutoOpened()
    navigate({ pathname: location.pathname, search, hash: location.hash },
      { state: { ...(location.state as object | null), [OVERLAY_OPENED_KEY]: true } })
  }, [status, autoOpened, location, navigate, markAutoOpened])
}
