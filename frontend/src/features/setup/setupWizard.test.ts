// Erststart-Assistent E6/E8: Schrittfolge und Fehlerzustand des Assistenten (Reducer).
import { describe, expect, it } from "vitest"
import { canApplyModel, INITIAL_WIZARD, wizardReducer, type WizardAction, type WizardState } from "./setupWizard"

const run = (actions: WizardAction[], from: WizardState = INITIAL_WIZARD) => actions.reduce(wizardReducer, from)
const REC = { provider_id: "anthropic", model: "claude-opus-4-8", candidates: ["claude-opus-4-8", "claude-haiku-4-5"] }

describe("wizardReducer – Schrittfolge", () => {
  it("Anbieter wählen → Zugang", () => {
    const s = run([{ type: "pick_provider", providerId: "anthropic" }])
    expect([s.step, s.providerId]).toEqual(["access", "anthropic"])
  })
  it("Zugang gespeichert → Modell, Empfehlung wird vorausgewählt", () => {
    const s = run([{ type: "pick_provider", providerId: "anthropic" }, { type: "busy" }, { type: "provider_saved" }, { type: "recommendation", recommendation: REC }])
    expect([s.step, s.model, s.busy]).toEqual(["model", "claude-opus-4-8", false])
  })
  it("Modell ist änderbar; eine eigene Wahl überschreibt die Empfehlung nicht", () => {
    const s = run([{ type: "pick_provider", providerId: "anthropic" }, { type: "provider_saved" }, { type: "set_model", model: "claude-haiku-4-5" }, { type: "recommendation", recommendation: REC }])
    expect(s.model).toBe("claude-haiku-4-5")
  })
  it("Modell übernommen → Testchat; Antwort wird gespeichert", () => {
    const s = run([{ type: "pick_provider", providerId: "anthropic" }, { type: "provider_saved" }, { type: "recommendation", recommendation: REC },
      { type: "model_applied" }, { type: "test_running" }, { type: "test_done", outcome: { ok: true, response: "Hallo!" } }])
    expect(s.step).toBe("test")
    expect(s.test).toEqual({ status: "ok", response: "Hallo!" })
  })
  it("Zurück geht einen Schritt zurück und setzt den Test zurück", () => {
    const s = run([{ type: "pick_provider", providerId: "anthropic" }, { type: "provider_saved" }, { type: "model_applied" }, { type: "back" }])
    expect([s.step, s.test.status]).toEqual(["model", "idle"])
  })
  it("anderer Anbieter verwirft alte Empfehlung und Modell", () => {
    const s = run([{ type: "pick_provider", providerId: "anthropic" }, { type: "provider_saved" }, { type: "recommendation", recommendation: REC }, { type: "back" }, { type: "back" }, { type: "pick_provider", providerId: "openai" }])
    expect([s.providerId, s.model, s.recommendation]).toEqual(["openai", "", null])
  })
})

describe("wizardReducer – Fehlerzustand", () => {
  it("Speichern fehlgeschlagen: bleibt im Schritt, Meldung sichtbar, nicht mehr beschäftigt", () => {
    const s = run([{ type: "pick_provider", providerId: "anthropic" }, { type: "busy" }, { type: "failed", message: "Ungültiger Schlüssel" }])
    expect([s.step, s.error, s.busy]).toEqual(["access", "Ungültiger Schlüssel", false])
  })
  it("Testchat fehlgeschlagen: Meldung im Test, Erneut testen räumt sie weg", () => {
    const failed = run([{ type: "model_applied" }, { type: "test_running" }, { type: "test_done", outcome: { ok: false, message: "invalid x-api-key" } }])
    expect(failed.test).toEqual({ status: "failed", message: "invalid x-api-key" })
    expect(wizardReducer(failed, { type: "test_running" }).test).toEqual({ status: "running" })
  })
  it("Weiter im Modell-Schritt nur mit Modell und nicht während einer Aktion", () => {
    expect(canApplyModel({ ...INITIAL_WIZARD, model: "" })).toBe(false)
    expect(canApplyModel({ ...INITIAL_WIZARD, model: "m", busy: true })).toBe(false)
    expect(canApplyModel({ ...INITIAL_WIZARD, model: "m" })).toBe(true)
  })
})
