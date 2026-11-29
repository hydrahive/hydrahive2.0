import { describe, expect, it } from "vitest"
import de from "@/i18n/locales/de/system.json"
import en from "@/i18n/locales/en/system.json"
import { agentLinkStateView } from "./_agentLinkHelpers"

// Review 29.11.2026, Welle 1, F2: drei Zustände, „nicht installiert“ neutral (nicht rot).
describe("agentLinkStateView", () => {
  it("nicht installiert ist neutral", () => {
    expect(agentLinkStateView({ connected: false, state: "not_installed" }))
      .toEqual({ tone: "neutral", labelKey: "agentlink.not_installed", notInstalled: true })
  })
  it("getrennt bleibt rot", () => {
    expect(agentLinkStateView({ connected: false, state: "disconnected" }).tone).toBe("danger")
    expect(agentLinkStateView({ connected: false, state: "disconnected" }).labelKey).toBe("agentlink.disconnected")
  })
  it("Fehler ist rot mit eigenem Text", () => {
    expect(agentLinkStateView({ connected: false, state: "error" }))
      .toEqual({ tone: "danger", labelKey: "agentlink.state_error", notInstalled: false })
  })
  it("älterer Kern ohne state fällt auf getrennt zurück", () => {
    expect(agentLinkStateView({ connected: false }).labelKey).toBe("agentlink.disconnected")
  })
  it("verbunden ist grün", () => {
    expect(agentLinkStateView({ connected: true, state: "connected" }).tone).toBe("success")
  })
  it("Texte in de und en", () => {
    for (const k of ["not_installed", "not_installed_hint", "state_error"]) {
      expect((de.agentlink as Record<string, string>)[k], `de ${k}`).toBeTruthy()
      expect((en.agentlink as Record<string, string>)[k], `en ${k}`).toBeTruthy()
    }
  })
})
