import { describe, expect, it } from "vitest"
import navDe from "@/i18n/locales/de/nav.json"
import memDe from "@/i18n/locales/de/memory.json"
import memEn from "@/i18n/locales/en/memory.json"
import page from "./MemoryPage.tsx?raw"

// Rückmeldung 28.11.2026: Hilfe und Wiki sagen „Gedächtnis“, Menü und Seite sagten „Memory“/„Agent-Memory“ –
// wer nach Gedächtnis suchte, fand die Seite nicht. Die Agentenliste war zugeklappt, die Seite blieb leer.
describe("Gedächtnis-Seite", () => {
  it("heißt im Menü und auf der Seite Gedächtnis", () => {
    expect(navDe.items.memory).toBe("Gedächtnis")
    expect(memDe.title).toBe("Gedächtnis")
  })
  it("englische Texte sind englisch und haben dieselben Schlüssel", () => {
    expect(memEn.title).toBe("Memory")
    expect(memEn.select_agent).not.toMatch(/Wähle|Agenten/)
    const keys = (o: object, p = ""): string[] =>
      Object.entries(o).flatMap(([k, v]) => (typeof v === "object" ? keys(v, `${p}${k}.`) : [`${p}${k}`]))
    expect(keys(memEn).sort()).toEqual(keys(memDe).sort())
  })
  it("Agentenliste ist beim Öffnen sichtbar", () => {
    expect(page).toMatch(/<CollapsibleSidebar defaultOpen>/)
  })
})
