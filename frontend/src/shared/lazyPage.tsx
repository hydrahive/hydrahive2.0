import { Loader2 } from "lucide-react"
import { lazy, type ComponentType } from "react"

/**
 * Lazy-Laden von Seiten mit benanntem Export (Review 29.11.2026, Etappe B).
 *
 * Schlägt der Chunk-Import fehl, war meist ein Update dazwischen: die alten
 * Dateinamen (Hash) gibt es auf dem Server nicht mehr. Dann einmal pro
 * Browser-Sitzung neu laden, statt eine leere Seite stehen zu lassen.
 */
const RELOAD_KEY = "hh-chunk-reload"

export function lazyPage<M extends Record<string, unknown>, K extends keyof M & string>(
  load: () => Promise<M>,
  name: K,
) {
  return lazy(async () => {
    try {
      const mod = await load()
      sessionStorage.removeItem(RELOAD_KEY)
      return { default: mod[name] as ComponentType }
    } catch (err) {
      if (typeof window !== "undefined" && !sessionStorage.getItem(RELOAD_KEY)) {
        sessionStorage.setItem(RELOAD_KEY, "1")
        window.location.reload()
      }
      throw err
    }
  })
}

/** Gemeinsamer Lade-Platzhalter für lazy Seiten (gleicher Stil wie im Settings-Hub). */
export function PageLoading() {
  return (
    <div className="flex h-40 items-center justify-center" role="status" aria-live="polite">
      <Loader2 size={20} className="animate-spin text-zinc-500" />
    </div>
  )
}
