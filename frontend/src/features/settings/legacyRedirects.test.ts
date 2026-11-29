// Plan docs/plans/meine-einstellungen.md, Task 1: alte Hub-Adressen für Admin-Dinge leiten ins Admin-Cockpit.
import { describe, expect, it } from "vitest"
import { isOverlayId } from "@/features/overlays/registry"
import { ADMIN_GROUP_TARGET, WORK_TOOL_TARGET, legacyTarget } from "./legacyRedirects"

describe("legacyTarget", () => {
  it.each([
    ["modules", "/admin?section=modules"], ["plugins", "/admin?section=plugins"],
    ["extensions", "/admin?section=extensions"],
    ["mcp", "/admin?section=mcp"], ["llm", "/admin?section=llm"],
    ["federation", "/admin?section=federation"], ["connections", "/admin?section=system"],
    ["system", "/admin?section=system"], ["settings_values", "/admin?section=system-settings"],
    ["users", "/admin?section=users"], ["zahnfee", "/admin?section=zahnfee"],
  ])("%s → %s", (group, target) => {
    expect(legacyTarget(group)).toBe(target)
  })

  // Review-Welle 2, E5: Skills und Butler nur noch unter „Arbeiten mit Agenten“.
  it.each([["skills", "/skills"], ["butler", "/butler"]])("%s → %s (Arbeitswerkzeug, nicht mehr im Hub)", (group, target) => {
    expect(legacyTarget(group)).toBe(target)
    expect(WORK_TOOL_TARGET[group]).toBe(target)
  })

  it.each(["agents", "projects", "communication", "credentials", "themes", "xyz", "toString", "constructor", undefined])(
    "%s bleibt im Hub", (group) => {
      expect(legacyTarget(group)).toBeNull()
    })

  it("jedes Ziel ist ein gültiges Admin-Fenster", () => {
    for (const target of Object.values(ADMIN_GROUP_TARGET)) {
      const section = new URL(target, "http://x").searchParams.get("section")
      expect(target.startsWith("/admin?section=")).toBe(true)
      expect(isOverlayId(section)).toBe(true)
    }
  })
})
