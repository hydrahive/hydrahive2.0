import { describe, expect, it } from "vitest"
import type { MyAccess } from "@/features/access/types"
import { adminOfflineActions } from "@/features/cockpit/actionRegistry"
import { OVERLAY_IDS, OVERLAYS, isOverlayId, overlayAllowed, overlayForPath, type OverlayId } from "./registry"

const user = (caps: Record<string, "use" | "manage"> = {}): MyAccess =>
  ({ admin: false, capabilities: caps, declared: ["core.vms", "core.containers", "core.federation"], groups: [] })
const admin: MyAccess = { admin: true, capabilities: {}, declared: [], groups: [] }
const allowedFor = (a: MyAccess | null) => OVERLAY_IDS.filter((id) => overlayAllowed(OVERLAYS[id], a)).sort()

describe("Fenster-Register", () => {
  it("kennt die 19 Admin-Fenster aus Welle 2 plus research-apis (Welle 3, W3c) und setup (Erststart, E6)", () => {
    expect(OVERLAY_IDS).toHaveLength(21)
    for (const id of ["users", "modules", "plugins", "credentials", "mcp", "llm", "extensions", "system",
      "system-settings", "containers", "vms", "nodes", "jobs", "scheduled-tasks", "access", "archive",
      "federation", "zahnfee", "agent-rights", "research-apis", "setup"]) expect(isOverlayId(id), id).toBe(true)
    expect(isOverlayId("archiv")).toBe(false)
    expect(isOverlayId("toString")).toBe(false)
    expect(isOverlayId(null)).toBe(false)
  })

  it("Zugriff je Fenster wie im Plan (Spec §3)", () => {
    const access = Object.fromEntries(OVERLAY_IDS.map((id) => [id, OVERLAYS[id].access]))
    expect(access).toEqual({
      users: "admin", modules: "admin", plugins: "admin", extensions: "admin", "system-settings": "admin",
      nodes: "admin", jobs: "admin", "scheduled-tasks": "admin", access: "admin", archive: "admin",
      "agent-rights": "admin", llm: "admin", zahnfee: "admin", "research-apis": "admin", setup: "admin",
      vms: { capability: "core.vms" }, containers: { capability: "core.containers" },
      federation: { capability: "core.federation" },
      system: "everyone", mcp: "everyone", credentials: "everyone",
    })
  })
})

describe("overlayAllowed – Matrix", () => {
  it("Admin darf alle 21", () => {
    expect(allowedFor(admin)).toEqual([...OVERLAY_IDS].sort())
  })

  it("Nutzer ohne Freigaben darf genau system, mcp, credentials", () => {
    expect(allowedFor(user())).toEqual(["credentials", "mcp", "system"])
  })

  it("Nutzer mit core.vms zusätzlich vms (use reicht)", () => {
    expect(allowedFor(user({ "core.vms": "use" }))).toEqual(["credentials", "mcp", "system", "vms"])
  })

  it("Freigaben für Container und Föderation wirken je Fenster", () => {
    expect(allowedFor(user({ "core.containers": "manage", "core.federation": "use" })))
      .toEqual(["containers", "credentials", "federation", "mcp", "system"])
  })

  it("admin-Fenster bleiben für Nutzer zu, auch mit allen Freigaben", () => {
    const a = user({ "core.vms": "manage", "core.containers": "manage", "core.federation": "manage" })
    for (const id of ["users", "llm", "zahnfee", "plugins", "research-apis", "setup"] as OverlayId[]) expect(overlayAllowed(OVERLAYS[id], a), id).toBe(false)
  })

  it("ohne geladene Freigaben (null) nichts", () => {
    expect(allowedFor(null)).toEqual([])
  })
})

describe("overlayForPath", () => {
  it("löst alte Adressen und Kachel-Aktionen auf", () => {
    expect(overlayForPath("/vms")).toBe("vms")
    expect(overlayForPath("/system/settings")).toBe("system-settings")
    expect(overlayForPath("/zahnfee-config")).toBe("zahnfee")
    expect(overlayForPath("/zahnfee")).toBe("zahnfee")     // seit W2b: Auswertung ist Reiter im Fenster
    expect(overlayForPath("/irgendwas", "archive")).toBe("archive")
    expect(overlayForPath("/skills")).toBeNull()
  })

  it("jede alte Adresse gehört genau einem Fenster", () => {
    const paths = OVERLAY_IDS.flatMap((id) => OVERLAYS[id].legacyPaths)
    expect(new Set(paths).size).toBe(paths.length)
  })

  it("jedes Fenster lädt lazy eine Komponente", () => {
    for (const id of OVERLAY_IDS) expect(typeof OVERLAYS[id].load, id).toBe("function")
  })
})

// Übernommen aus cockpit/admin/adminOverlayRegistry.test.ts (Archiv, Föderation, Zahnfee, Agenten-Rechte).
describe("bisherige Admin-Einstiege bleiben erreichbar", () => {
  it("Archiv: Kachel „Archiv“ (adminOfflineActions) und /archive öffnen das Fenster", () => {
    const entry = adminOfflineActions.find((a) => a.id === "archive")
    expect(entry?.path).toBe("/archive")
    expect(overlayForPath(entry!.path, entry!.id)).toBe("archive")
  })
  it("Föderation über /federation, Agenten-Rechte über /agent-rights", () => {
    expect(overlayForPath("/federation")).toBe("federation")
    expect(overlayForPath("/agent-rights")).toBe("agent-rights")
  })
})
