// Review-Welle 2, N5: jeder Bereich genau einmal, Einträge ohne Freigabe ausgeblendet.
import { describe, expect, it } from "vitest"
import type { MyAccess } from "@/features/access/types"
import { AREAS, HIDDEN_PATHS } from "@/features/startdesk/areas"
import { fillAreas } from "@/features/startdesk/areaLogic"
import { OVERLAY_ACCESS, overlayPathVisible, type OverlayId } from "@/features/overlays/overlayAccess"
import { NAV_ITEMS, visibleItems } from "./nav-config"

const user = (caps: Record<string, "use" | "manage"> = {}): MyAccess =>
  ({ admin: false, capabilities: caps, declared: ["core.vms", "core.containers", "core.federation"], groups: [] })
const admin: MyAccess = { admin: true, capabilities: {}, declared: [], groups: [] }
const paths = (role: string, access: MyAccess | null) => visibleItems(role, access).map((i) => i.path)
const dups = (xs: string[]) => xs.filter((p, i) => xs.indexOf(p) !== i)

describe("N5: jeder Pfad genau einmal", () => {
  it("NAV_ITEMS ohne doppelte Pfade", () => {
    expect(dups(NAV_ITEMS.map((i) => i.path))).toEqual([])
  })
  it("Startseiten-Bereiche ohne doppelte Pfade (über alle Bereiche)", () => {
    expect(dups(AREAS.flatMap((a) => a.paths))).toEqual([])
  })
  it("jeder Kern-Eintrag hat genau einen Bereich oder ist bewusst versteckt", () => {
    for (const i of NAV_ITEMS) {
      const n = AREAS.filter((a) => a.paths.includes(i.path)).length
      expect(n + Number(HIDDEN_PATHS.includes(i.path)), i.path).toBe(1)
    }
  })
  it("Startseite und Bereichsleiste zeigen jeden sichtbaren Pfad genau einmal (Admin und Nutzer)", () => {
    for (const [role, access, isAdmin] of [["admin", admin, true], ["user", user(), false]] as const) {
      const shown = fillAreas(visibleItems(role, access), isAdmin).flatMap((g) => g.items.map((i) => i.path))
      expect(dups(shown), role).toEqual([])
    }
  })
  it("visibleItems liefert keinen Pfad doppelt", () => {
    expect(dups(paths("admin", admin))).toEqual([])
  })
})

describe("N5: ohne Freigabe ausgeblendet", () => {
  const FREIGABE_FENSTER = ["/vms", "/containers", "/federation"]
  const ADMIN_FENSTER = ["/plugins", "/zahnfee", "/llm"]

  it("Nutzer ohne Freigabe sieht /vms, /containers, /federation, /plugins, /zahnfee nicht", () => {
    const p = paths("user", user())
    for (const x of [...FREIGABE_FENSTER, ...ADMIN_FENSTER]) expect(p, x).not.toContain(x)
  })
  it("Nutzer mit core.vms sieht /vms, aber weiter keine Admin-Fenster", () => {
    const p = paths("user", user({ "core.vms": "use" }))
    expect(p).toContain("/vms")
    expect(p).not.toContain("/containers")
    for (const x of ADMIN_FENSTER) expect(p, x).not.toContain(x)
  })
  it("Fenster für alle (/mcp) sieht jeder Nutzer", () => {
    expect(paths("user", user())).toContain("/mcp")
  })
  it("Admin sieht alle Fenster-Einträge des Menüs", () => {
    const p = paths("admin", admin)
    for (const x of ["/vms", "/containers", "/federation", "/mcp", "/plugins", "/zahnfee"]) expect(p, x).toContain(x)
  })
  it("Freigaben noch nicht geladen: Nutzer sieht keine Freigabe-/Admin-Fenster, Admin alles", () => {
    expect(paths("user", null)).not.toContain("/vms")
    expect(paths("user", null)).not.toContain("/plugins")
    expect(paths("user", null)).toContain("/mcp")
    expect(paths("admin", null)).toContain("/vms")
  })
  it("overlayPathVisible: null für Pfade ohne Fenster, sonst Freigabe", () => {
    expect(overlayPathVisible("/projects", "user", user())).toBeNull()
    expect(overlayPathVisible("/vms", "user", user({ "core.vms": "use" }))).toBe(true)
    expect(overlayPathVisible("/llm", "user", user({ "core.vms": "manage" }))).toBe(false)
  })
  it("Fenster-Pfade des Menüs stehen im Register (eine Quelle für Zugriff und Adresse)", () => {
    const legacy = (Object.keys(OVERLAY_ACCESS) as OverlayId[]).flatMap((id) => OVERLAY_ACCESS[id].legacyPaths)
    for (const x of ["/vms", "/containers", "/federation", "/mcp", "/plugins", "/zahnfee"]) expect(legacy, x).toContain(x)
  })
})
