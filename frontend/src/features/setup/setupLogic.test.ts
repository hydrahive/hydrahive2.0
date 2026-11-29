// Erststart-Assistent E6/E8: Öffnungslogik und Hilfsfunktionen (docs/specs/erststart-assistent.md).
import { describe, expect, it } from "vitest"
import type { LlmConfig } from "@/features/llm/api"
import { isLlmNotConfigured, mergeProvider, nextStep, noticeMode, prevStep, providerDraft, providerLabel, SETUP_STEPS, shouldAutoOpen, type SetupStatus } from "./setupLogic"

const st = (o: Partial<SetupStatus>): SetupStatus => ({ llm_ready: false, reason: "llm_no_config", is_admin: true, skipped: false, ...o })
const cfg = (ids: string[]): LlmConfig => ({ providers: ids.map((id) => ({ id, name: id, api_key: "k", models: [] })), default_model: "", embed_model: "e", media_models: { image: "x" } })

describe("shouldAutoOpen – Öffnungslogik", () => {
  it("öffnet für Admin ohne Sprachmodell und ohne Überspringen", () => {
    expect(shouldAutoOpen(st({}))).toBe(true)
  })
  it("öffnet nicht für Nicht-Admins", () => {
    expect(shouldAutoOpen(st({ is_admin: false }))).toBe(false)
  })
  it("öffnet nicht nach Überspringen", () => {
    expect(shouldAutoOpen(st({ skipped: true }))).toBe(false)
  })
  it("öffnet nicht, wenn ein Sprachmodell bereit ist", () => {
    expect(shouldAutoOpen(st({ llm_ready: true, reason: null }))).toBe(false)
  })
  it("öffnet nicht, solange der Status fehlt oder in dieser Sitzung schon von selbst geöffnet wurde", () => {
    expect(shouldAutoOpen(null)).toBe(false)
    expect(shouldAutoOpen(st({}), true)).toBe(false)
  })
})

describe("Schrittfolge", () => {
  it("Anbieter → Zugang → Modell → Testchat, Ränder bleiben stehen", () => {
    expect(SETUP_STEPS).toEqual(["provider", "access", "model", "test"])
    expect(nextStep("provider")).toBe("access")
    expect(nextStep("test")).toBe("test")
    expect(prevStep("model")).toBe("access")
    expect(prevStep("provider")).toBe("provider")
  })
})

describe("mergeProvider – Anbieter an die bestehende Konfiguration anhängen", () => {
  it("hängt einen neuen Anbieter an, alle anderen Felder bleiben", () => {
    const next = mergeProvider(cfg(["openai"]), { id: "anthropic", name: "Anthropic", api_key: "sk", models: [] })
    expect(next.providers.map((p) => p.id)).toEqual(["openai", "anthropic"])
    expect(next.embed_model).toBe("e")
    expect(next.media_models).toEqual({ image: "x" })
  })
  it("ersetzt einen Anbieter mit gleicher ID statt ihn doppelt anzulegen", () => {
    const next = mergeProvider(cfg(["openai", "anthropic"]), { id: "anthropic", name: "A", api_key: "neu", models: [] })
    expect(next.providers.map((p) => p.id)).toEqual(["openai", "anthropic"])
    expect(next.providers[1].api_key).toBe("neu")
  })
  it("Vorbelegung: vorhandener Eintrag, sonst leer mit ID und Name", () => {
    expect(providerDraft(cfg(["openai"]), "openai", "OpenAI").api_key).toBe("k")
    expect(providerDraft(null, "groq", "Groq")).toEqual({ id: "groq", name: "Groq", api_key: "", models: [] })
    expect(providerLabel("anthropic")).toBe("Anthropic")
    expect(providerLabel("unbekannt")).toBe("unbekannt")
  })
})

describe("noticeMode und 409", () => {
  it("Hinweis nur ohne Sprachmodell, Knopf-Variante nur für Admins", () => {
    expect(noticeMode(st({}))).toBe("admin")
    expect(noticeMode(st({ is_admin: false }))).toBe("user")
    expect(noticeMode(st({ llm_ready: true }))).toBe("none")
    expect(noticeMode(null)).toBe("none")
  })
  it("erkennt 409 llm_not_configured am Fehlercode", () => {
    expect(isLlmNotConfigured(Object.assign(new Error("x"), { code: "llm_not_configured" }))).toBe(true)
    expect(isLlmNotConfigured(new Error("x"))).toBe(false)
  })
})
