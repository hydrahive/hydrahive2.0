// Plan docs/plans/meine-einstellungen.md, Task 2: „Meine Einstellungen“ zeigt nur, was jeder Nutzer selbst einstellt.
import { describe, expect, it, vi } from "vitest"

vi.mock("react", async (orig) => ({ ...(await orig<typeof import("react")>()), lazy: () => () => null }))
import { SETTINGS_GROUPS } from "./registry"
import { ADMIN_GROUP_TARGET, WORK_TOOL_TARGET } from "./legacyRedirects"

describe("Meine Einstellungen: Gruppen", () => {
  it("genau die vier persönlichen Gruppen, in dieser Reihenfolge (Skills/Butler seit Welle 2 E5 nicht mehr)", () => {
    expect(SETTINGS_GROUPS.map((g) => g.id)).toEqual(["agents", "projects", "communication", "credentials"])
  })
  it("keine Gruppe hat ein Zuhause als Arbeitswerkzeug (Skills, Butler)", () => {
    const tools = Object.keys(WORK_TOOL_TARGET)
    expect(SETTINGS_GROUPS.filter((g) => tools.includes(g.id))).toEqual([])
  })
  it("keine Gruppe hat ein Zuhause im Admin-Cockpit", () => {
    const admin = Object.keys(ADMIN_GROUP_TARGET)
    expect(SETTINGS_GROUPS.filter((g) => admin.includes(g.id))).toEqual([])
  })
  it("keine Gruppe ist nur für Admins", () => {
    expect(SETTINGS_GROUPS.filter((g) => g.adminOnly)).toEqual([])
  })
})

// Plan docs/plans/meine-einstellungen-kompakt.md: zentriert. Seit Butler nicht mehr im Hub ist, ist keine Gruppe „breit“.
describe("Meine Einstellungen: Breite", () => {
  it("keine Gruppe ist eine breite Arbeitsfläche", () => {
    expect(SETTINGS_GROUPS.filter((g) => g.wide).map((g) => g.id)).toEqual([])
  })
})
