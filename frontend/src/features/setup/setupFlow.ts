// Ablauf des Assistenten (docs/specs/erststart-assistent.md): PUT /api/llm → recommended →
// PUT /api/llm/default/chat (zieht den Master nach) → POST /api/llm/test. Abhängigkeiten werden
// übergeben, damit die Reihenfolge ohne Netz testbar ist.
import { llmApi, type LlmConfig, type LlmProvider } from "@/features/llm/api"
import { setupApi } from "./setupApi"
import { errorMessage, mergeProvider, type Recommendation, type SetupStatus } from "./setupLogic"

export interface SetupDeps {
  getConfig: () => Promise<LlmConfig>
  updateConfig: (cfg: LlmConfig) => Promise<LlmConfig>
  recommended: (providerId: string) => Promise<Recommendation>
  setDefault: (purpose: string, model: string) => Promise<unknown>
  test: (model: string) => Promise<{ ok: boolean; response: string }>
}

export const SETUP_DEPS: SetupDeps = {
  getConfig: () => llmApi.getConfig(),
  updateConfig: (cfg) => llmApi.updateConfig(cfg),
  recommended: (id) => setupApi.recommended(id),
  setDefault: (purpose, model) => llmApi.setDefault(purpose, model),
  test: (model) => llmApi.testConnection(model),
}

/**
 * Anbieter speichern: erst die aktuelle Konfiguration holen und den Anbieter anhängen. Nie eine Liste
 * nur mit dem neuen Anbieter schicken (PUT /api/llm schreibt die ganze Datei; Schutz `allow_clear`).
 */
export async function saveProvider(deps: SetupDeps, provider: LlmProvider): Promise<LlmConfig> {
  const current = await deps.getConfig()
  return deps.updateConfig(mergeProvider(current, provider))
}

/** Empfehlung aus dem Katalog (E4); `model` ist die Vorauswahl, `candidates` die Auswahl. */
export function loadRecommendation(deps: SetupDeps, providerId: string): Promise<Recommendation> {
  return deps.recommended(providerId)
}

/** Standardmodell (Zweck chat) setzen; der Server zieht dabei den fehlenden Master des Admins nach. */
export async function applyModel(deps: SetupDeps, model: string): Promise<void> {
  await deps.setDefault("chat", model)
}

export type TestOutcome = { ok: true; response: string } | { ok: false; message: string }

/** Testchat: sichtbare Antwort bei Erfolg, verständliche Meldung bei Fehler (wirft nie). */
export async function runTest(deps: SetupDeps, model: string, fallback: string): Promise<TestOutcome> {
  try {
    const r = await deps.test(model)
    return { ok: true, response: (r.response ?? "").trim() }
  } catch (e) {
    return { ok: false, message: errorMessage(e, fallback) }
  }
}

/** Abschluss nach erfolgreichem Test: erst den Status neu laden (Hinweis/Auto-Öffnen verschwinden), dann schließen. */
export async function finishSetup(reloadStatus: () => Promise<void>, close: () => void): Promise<void> {
  await reloadStatus()
  close()
}

/**
 * Überspringen (E7): „übersprungen“ für diesen Admin speichern (PUT /api/setup/skip), den zurückgegebenen Status
 * übernehmen (Hinweis auf der Startseite bleibt, Auto-Öffnen ist aus) und das Fenster schließen.
 */
export async function skipSetup(
  skip: () => Promise<SetupStatus>, setStatus: (s: SetupStatus) => void, close: () => void,
): Promise<void> {
  setStatus(await skip())
  close()
}
