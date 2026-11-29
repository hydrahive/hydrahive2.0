// Erststart-Assistent, Etappe E2 (docs/specs/erststart-assistent.md): reine Logik ohne DOM und ohne Netz.
import type { LlmConfig, LlmProvider } from "@/features/llm/api"
import { KNOWN_PROVIDERS } from "@/features/llm/_llm_providers"

/** Antwort von GET /api/setup/status (Etappe E1). */
export interface SetupStatus {
  llm_ready: boolean
  reason: "llm_no_config" | "llm_no_model" | "llm_no_provider" | null
  is_admin: boolean
  skipped: boolean
}

/** Stufen eines Anbieters (Modellstufen S1/S2): fehlende Stufe = null, dann keine Karte. */
export const MODEL_TIERS = ["recommended", "budget", "strong"] as const
export type ModelTier = (typeof MODEL_TIERS)[number]
export type ModelTiers = Record<ModelTier, string | null>

/** Antwort von GET /api/llm/catalog/recommended (Etappe E1, E4; Stufen seit #849). `model` = `tiers.recommended`. */
export interface Recommendation {
  provider_id: string
  model: string | null
  /** Fehlt bei älteren Servern; dann gibt es keine Karten, nur „Alle Modelle…“. */
  tiers?: ModelTiers
  candidates: string[]
}

export interface TierCard { tier: ModelTier; model: string }

/** Karten für Schritt 3 in fester Reihenfolge Empfohlen → Günstig → Stark; Stufen ohne Modell fehlen. */
export function tierCards(rec: Recommendation | null): TierCard[] {
  const tiers = rec?.tiers
  if (!tiers) return []
  const seen = new Set<string>()
  return MODEL_TIERS.flatMap((tier) => {
    const model = tiers[tier]
    if (!model || seen.has(model)) return []
    seen.add(model)
    return [{ tier, model }]
  })
}

/** Vorauswahl in Schritt 3: die Stufe „Empfohlen“, sonst `model`, sonst leer (freie Eingabe). Nie die starke Stufe. */
export function preselectedModel(rec: Recommendation): string {
  return rec.tiers?.recommended || rec.model || ""
}

/** Welche Karte gerade gewählt ist (null = ein Modell aus „Alle Modelle…“ bzw. frei eingetippt). */
export function selectedTier(cards: TierCard[], model: string): ModelTier | null {
  return cards.find((c) => c.model === model)?.tier ?? null
}

/**
 * Öffnet sich der Assistent von selbst? Nur für Admins, solange kein Sprachmodell eingerichtet ist und
 * der Admin nicht übersprungen hat. `alreadyOpened`: in dieser Sitzung schon einmal von selbst geöffnet
 * (Schließen per X heißt „später“, nicht „überspringen“ – dann nicht sofort wieder aufgehen).
 */
export function shouldAutoOpen(status: SetupStatus | null, alreadyOpened = false): boolean {
  return Boolean(status && status.is_admin && !status.llm_ready && !status.skipped && !alreadyOpened)
}

export type NoticeMode = "none" | "admin" | "user"

/** Hinweis auf der Startseite: solange kein Sprachmodell da ist; Knopf „Jetzt einrichten“ nur für Admins. */
export function noticeMode(status: SetupStatus | null): NoticeMode {
  if (!status || status.llm_ready) return "none"
  return status.is_admin ? "admin" : "user"
}

/** Schrittfolge: Anbieter → Zugang (Key/OAuth) → Modell → Testchat. */
export const SETUP_STEPS = ["provider", "access", "model", "test"] as const
export type SetupStep = (typeof SETUP_STEPS)[number]

export function stepIndex(step: SetupStep): number {
  return SETUP_STEPS.indexOf(step)
}

export function nextStep(step: SetupStep): SetupStep {
  return SETUP_STEPS[Math.min(stepIndex(step) + 1, SETUP_STEPS.length - 1)]
}

export function prevStep(step: SetupStep): SetupStep {
  return SETUP_STEPS[Math.max(stepIndex(step) - 1, 0)]
}

/**
 * Anbieter in die bestehende Konfiguration übernehmen: gleiche ID ersetzen, sonst anhängen. Alles andere
 * (weitere Anbieter, Modelle, Media-Backends) bleibt – PUT /api/llm schreibt die ganze Datei.
 */
export function mergeProvider(config: LlmConfig, provider: LlmProvider): LlmConfig {
  const exists = config.providers.some((p) => p.id === provider.id)
  const providers = exists
    ? config.providers.map((p) => (p.id === provider.id ? provider : p))
    : [...config.providers, provider]
  return { ...config, providers }
}

/** Vorbelegung für das Zugangs-Formular: vorhandener Eintrag aus der Konfiguration, sonst leer mit ID/Name. */
export function providerDraft(config: LlmConfig | null, id: string, name: string): LlmProvider {
  return config?.providers.find((p) => p.id === id) ?? { id, name, api_key: "", models: [] }
}

/** Buddy-Routen antworten ohne Sprachmodell mit 409 `llm_not_configured` (Etappe E1). */
export function isLlmNotConfigured(error: unknown): boolean {
  return typeof error === "object" && error !== null && (error as { code?: unknown }).code === "llm_not_configured"
}

/** Lesbare Fehlermeldung (api-client übersetzt `coded`-Fehler bereits über errors.json). */
export function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback
}

/** Anzeigename eines Anbieters aus der vorhandenen Anbieterliste, sonst die ID. */
export function providerLabel(id: string): string {
  return KNOWN_PROVIDERS.find((p) => p.id === id)?.name ?? id
}
