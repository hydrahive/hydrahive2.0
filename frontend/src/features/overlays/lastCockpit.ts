import { useEffect } from "react"

/**
 * Zuletzt genutzte Cockpit-Route (Review-Welle 2, E1 Variante B).
 * Alte Adressen wie `/users` öffnen ihr Fenster über diesem Cockpit statt auf einer eigenen Seite.
 */
export const LAST_COCKPIT_KEY = "hh.lastCockpit"
export const DEFAULT_COCKPIT = "/dashboard"

export function rememberCockpit(pathname: string): void {
  try { sessionStorage.setItem(LAST_COCKPIT_KEY, pathname) } catch { /* privater Modus o. ä. */ }
}

/** Gemerkte Cockpit-Route oder `/dashboard`. Nur sichere, lokale Pfade (kein `//host`, keine Query). */
export function lastCockpit(): string {
  let v: string | null = null
  try { v = sessionStorage.getItem(LAST_COCKPIT_KEY) } catch { v = null }
  if (!v || !v.startsWith("/") || v.startsWith("//") || /[?#\\]/.test(v)) return DEFAULT_COCKPIT
  return v
}

/** Welche Route das Layout merken soll (null = keine). `/admin` nur für Admins. */
export function cockpitToRemember(pathname: string, isCockpitRoute: boolean, role: string | null): string | null {
  if (!isCockpitRoute) return null
  if ((pathname === "/admin" || pathname.startsWith("/admin/")) && role !== "admin") return null
  return pathname
}

/** Im Layout: beim Betreten einer Cockpit-Route merken (null = keine Cockpit-Route). */
export function useRememberCockpit(cockpitPath: string | null): void {
  useEffect(() => { if (cockpitPath) rememberCockpit(cockpitPath) }, [cockpitPath])
}
