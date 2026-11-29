import type { OverlayId } from "./registry"

/** Merker im History-State: dieses Fenster wurde per open() in dieser Sitzung geöffnet (close() geht dann zurück). */
export const OVERLAY_OPENED_KEY = "hhOverlayOpened"

/** URL-Teile, die zu genau einem Fenster gehören und beim Wechsel/Schließen wegmüssen. */
export const OVERLAY_SCOPED = ["container", "tab"] as const

/**
 * Neue Such-Parameter für einen Fensterwechsel; fremde Parameter bleiben, die Eingabe bleibt unverändert.
 * `extra` setzt fensterbezogene Werte des neuen Fensters (z. B. `tab`, `container`).
 */
export function nextOverlayParams(
  current: URLSearchParams,
  overlay: OverlayId | null,
  extra: Record<string, string | null | undefined> = {},
): URLSearchParams {
  const next = new URLSearchParams(current)
  OVERLAY_SCOPED.forEach((key) => next.delete(key))
  if (overlay) {
    next.set("section", overlay)
    for (const [k, v] of Object.entries(extra)) if (v) next.set(k, v)
  } else {
    next.delete("section")
  }
  return next
}
