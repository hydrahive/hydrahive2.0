import { useEffect, useState } from "react"
import { blenderApi, blenderOutcome, type BlenderStatus } from "./blenderApi"
import { startPolling } from "@/shared/usePolling"

export type BlenderAction = "install" | "uninstall"
export type BlenderPhase = "idle" | "confirm" | "running" | "done" | "failed"

const POLL_MS = 2000
const MAX_WAIT_MS = 60 * 60 * 1000

export function useBlender() {
  const [status, setStatus] = useState<BlenderStatus | null>(null)
  const [action, setAction] = useState<BlenderAction>("install")
  const [phase, setPhase] = useState<BlenderPhase>("idle")
  const [log, setLog] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)

  async function reload() {
    try {
      const next = await blenderApi.status()
      setStatus(next)
      return next
    } catch {
      return null
    }
  }

  useEffect(() => {
    const first = setTimeout(() => {
      void reload().then((next) => {
        // Nach einem Neuladen der Seite eine laufende Blender-Aktion wieder anzeigen.
        if (next?.running && next.running_action?.startsWith("blender-")) {
          setAction(next.running_action === "blender-uninstall" ? "uninstall" : "install")
          setPhase("running")
        }
      })
    }, 0)
    return () => clearTimeout(first)
  }, [])

  useEffect(() => {
    if (phase !== "running") return
    let alive = true
    const startedAt = Date.now()
    async function poll() {
      try {
        const r = await blenderApi.log(300)
        if (!alive) return
        if (r.exists) setLog(r.lines)
        const next = await reload()
        if (!alive || next?.running) return
        const outcome = blenderOutcome(r.lines)
        if (outcome === "ok") setPhase("done")
        else if (outcome === "failed") setPhase("failed")
      } catch { /* Server kann kurz weg sein, weiter pollen */ }
      if (alive && Date.now() - startedAt > MAX_WAIT_MS) setPhase("failed")
    }
    void poll()
    const stop = startPolling(poll, POLL_MS)
    return () => { alive = false; stop() }
  }, [phase])

  function ask(next: BlenderAction) {
    setAction(next); setError(null); setPhase("confirm")
  }

  async function confirm() {
    setError(null); setLog([])
    try {
      await (action === "install" ? blenderApi.install() : blenderApi.uninstall())
      setPhase("running")
    } catch (e) {
      setPhase("failed")
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  function close() {
    setPhase("idle"); setLog([]); setError(null)
  }

  return { status, action, phase, log, error, ask, confirm, close }
}
