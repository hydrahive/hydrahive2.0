import { api } from "@/shared/api-client"
import type { Recommendation, SetupStatus } from "./setupLogic"

/** Endpunkte der ersten Einrichtung (docs/specs/erststart-assistent.md, Etappe E1). */
export const setupApi = {
  status: () => api.get<SetupStatus>("/setup/status"),
  /** Nur Admins. `false` setzt „übersprungen“ zurück. */
  skip: (skipped = true) => api.put<SetupStatus>("/setup/skip", { skipped }),
  /** Nur Admins; 404 `llm_provider_not_configured`, wenn der Anbieter nicht in der llm.json steht. */
  recommended: (providerId: string) =>
    api.get<Recommendation>(`/llm/catalog/recommended?provider_id=${encodeURIComponent(providerId)}`),
}
