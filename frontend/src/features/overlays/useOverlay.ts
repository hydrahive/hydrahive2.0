import { useCallback } from "react"
import { useLocation, useNavigate, useSearchParams } from "react-router-dom"
import { nextOverlayParams } from "./overlayParams"
import { isOverlayId, type OverlayId } from "./registry"

/** Merker im History-State: dieses Fenster wurde per open() in dieser Sitzung geöffnet. */
const OPENED_KEY = "hhOverlayOpened"

/**
 * Fenster öffnen/schließen über `?section=` (Review-Welle 2, W2a).
 *
 * open() legt einen History-Eintrag an (Browser-Zurück schließt das Fenster).
 * close() geht genau diesen Eintrag zurück, wenn das Fenster per open() kam –
 * so entsteht kein Doppel-Eintrag. Kam das Fenster über eine Adresse
 * (Lesezeichen, OverlayEntry), entfernt close() die Parameter per replace und
 * die Seite darunter bleibt.
 */
export function useOverlay(): {
  overlay: OverlayId | null
  requested: string | null
  open: (id: OverlayId, params?: Record<string, string | null | undefined>) => void
  close: () => void
} {
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const requested = searchParams.get("section")
  const overlay = isOverlayId(requested) ? requested : null

  const open = useCallback((id: OverlayId, params: Record<string, string | null | undefined> = {}) => {
    const next = nextOverlayParams(new URLSearchParams(location.search), id, params)
    const alreadyOpen = isOverlayId(new URLSearchParams(location.search).get("section"))
    // Wechsel zwischen Fenstern ersetzt den Eintrag, damit Zurück direkt ins Cockpit führt.
    navigate({ pathname: location.pathname, search: `?${next}`, hash: location.hash },
      { replace: alreadyOpen, state: { ...(location.state as object | null), [OPENED_KEY]: true } })
  }, [location, navigate])

  const close = useCallback(() => {
    const opened = Boolean((location.state as Record<string, unknown> | null)?.[OPENED_KEY])
    if (opened && window.history.length > 1) {
      navigate(-1)
      return
    }
    const next = nextOverlayParams(new URLSearchParams(location.search), null).toString()
    navigate({ pathname: location.pathname, search: next ? `?${next}` : "", hash: location.hash }, { replace: true })
  }, [location, navigate])

  return { overlay, requested, open, close }
}
