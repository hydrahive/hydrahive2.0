import { useCallback, useEffect, useState } from "react"
import { localMediaApi, type LocalMediaModel } from "./localMediaApi"
import { startPolling } from "@/shared/usePolling"

const POLL_MS = 3000

/** Zusatzmodelle: Liste, Lizenz-Häkchen je Modell und der Laden-Klick. */
export function useLocalMediaModels(active: boolean) {
  const [models, setModels] = useState<LocalMediaModel[]>([])
  const [accepted, setAccepted] = useState<Record<string, boolean>>({})
  const [asking, setAsking] = useState<LocalMediaModel | null>(null)
  const [error, setError] = useState<string | null>(null)
  const loading = models.some((m) => m.state === "loading")

  const reload = useCallback(async () => {
    try { setModels((await localMediaApi.models()).models) } catch { /* nächster Versuch */ }
  }, [])

  useEffect(() => {
    if (!active) return
    const first = setTimeout(() => { void reload() }, 0)
    return () => clearTimeout(first)
  }, [active, reload])

  useEffect(() => {
    if (!active || !loading) return
    return startPolling(() => { void reload() }, POLL_MS)
  }, [active, loading, reload])

  function toggle(id: string) { setAccepted((a) => ({ ...a, [id]: !a[id] })) }

  async function load() {
    const m = asking
    if (!m || !accepted[m.id]) return
    setAsking(null); setError(null)
    try {
      await localMediaApi.installModel(m.id, m.size_bytes)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
    await reload()
  }

  return { models, accepted, asking, error, toggle, ask: setAsking, cancel: () => setAsking(null), load }
}
