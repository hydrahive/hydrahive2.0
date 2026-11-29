import { isLlmNotConfigured } from "@/features/setup/setupLogic"

/**
 * Fehler beim Laden bzw. Zurücksetzen des Buddys einordnen: 409 `llm_not_configured` (noch kein Sprachmodell,
 * Erststart E1) wird zum Hinweis statt Seitenfehler; alles andere bleibt eine sichtbare Fehlermeldung.
 */
export function buddyLoadError(e: unknown): { noLlm: true } | { noLlm: false; message: string } {
  if (isLlmNotConfigured(e)) return { noLlm: true }
  return { noLlm: false, message: e instanceof Error ? e.message : "Fehler" }
}
