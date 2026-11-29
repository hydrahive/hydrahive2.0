import { useEffect, useState } from "react"
import { llmApi } from "@/features/llm/api"

/** Aktuelles Chat-Standardmodell (llm.json `default_model`). undefined = lädt noch, "" = nicht gesetzt. */
export function useChatDefaultModel(): string | undefined {
  const [model, setModel] = useState<string | undefined>(undefined)
  useEffect(() => {
    let alive = true
    llmApi.getConfig()
      .then((cfg) => { if (alive) setModel(cfg.default_model ?? "") })
      .catch(() => { if (alive) setModel("") })
    return () => { alive = false }
  }, [])
  return model
}
