import { useEffect, useRef } from "react"

/** Ruft fn alle ms auf, solange der Tab sichtbar ist. Versteckt → Pause;
 *  wieder sichtbar → sofort ein Aufruf, dann wieder im Takt. Gibt die Stopp-Funktion zurück. */
export function startPolling(fn: () => unknown, ms: number): () => void {
  let id: ReturnType<typeof setInterval> | undefined
  const stop = () => { clearInterval(id); id = undefined }
  const sync = (now: boolean) => {
    if (document.visibilityState === "hidden") return stop()
    if (id !== undefined) return
    if (now) void fn()
    id = setInterval(() => void fn(), ms)
  }
  const onVis = () => sync(true)
  document.addEventListener("visibilitychange", onVis)
  sync(false)
  return () => { stop(); document.removeEventListener("visibilitychange", onVis) }
}

/** Polling-Hook: wie setInterval im useEffect, aber mit Sichtbarkeits-Pause (startPolling),
 *  Aufräumen beim Unmount und immer der aktuellen fn. ms = null/0 → aus. Kein Sofortaufruf beim Start. */
export function usePolling(fn: () => unknown, ms: number | null | false): void {
  const ref = useRef(fn)
  useEffect(() => { ref.current = fn })
  useEffect(() => (ms ? startPolling(() => ref.current(), ms) : undefined), [ms])
}
