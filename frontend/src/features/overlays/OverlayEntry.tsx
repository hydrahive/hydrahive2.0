import { Navigate, useLocation } from "react-router-dom"
import { lastCockpit } from "./lastCockpit"
import { nextOverlayParams } from "./overlayParams"
import type { OverlayId } from "./registry"

/**
 * Einstieg für eine alte Seiten-Adresse (Review-Welle 2, E1 Variante B).
 *
 * `/users`, `/vms?tab=isos` … öffnen ihr Fenster über dem zuletzt genutzten
 * Cockpit (`hh.lastCockpit`, sonst `/dashboard`) – für Admins und Nutzer gleich.
 * Reiter und andere Werte der alten Adresse kommen mit (`tab`, `container`, …).
 * Ob das Fenster öffnet oder „Kein Zugriff“ erscheint, entscheidet der OverlayHost.
 * `replace`: die alte Adresse bleibt nicht in der History (kein Rücksprung-Kreis).
 */
export function OverlayEntry({ id, tab }: { id: OverlayId; tab?: string }) {
  const { search } = useLocation()
  const current = new URLSearchParams(search)
  const params = nextOverlayParams(new URLSearchParams(), id, { tab: current.get("tab") ?? tab })
  current.forEach((value, key) => { if (key !== "section" && key !== "tab") params.set(key, value) })
  return <Navigate to={`${lastCockpit()}?${params}`} replace />
}
