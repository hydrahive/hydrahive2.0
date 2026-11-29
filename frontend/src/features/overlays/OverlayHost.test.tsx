// Review-Welle 2, W2a: Host öffnet per ?section= nur erlaubte Fenster, sonst Hinweis „Kein Zugriff“.
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"

const h = vi.hoisted(() => ({
  access: null as null | { admin: boolean; capabilities: Record<string, string>; declared: string[]; groups: [] },
  role: "user" as string | null,
  loaded: [] as string[],
}))
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("@/features/access/useMyAccess", () => ({ useMyAccess: () => h.access }))
vi.mock("@/features/auth/useAuthStore", () => ({ useAuthStore: (sel: (s: { role: string | null }) => unknown) => sel({ role: h.role }) }))
vi.mock("./registry", async (orig) => {
  const real = await orig<typeof import("./registry")>()
  // Echte Zugriffsregeln, aber Lader, die nur protokollieren (kein echter Fenster-Import).
  const fake = Object.fromEntries(Object.entries(real.OVERLAYS).map(([id, def]) => [id, {
    ...def,
    load: () => { h.loaded.push(id); return new Promise(() => {}) },
  }]))
  return { ...real, OVERLAYS: fake }
})
import { OverlayHost } from "./OverlayHost"

const user = (caps: Record<string, string> = {}) => ({ admin: false, capabilities: caps, declared: ["core.vms"], groups: [] as [] })
const render = (url: string) => renderToStaticMarkup(<MemoryRouter initialEntries={[url]}><OverlayHost /></MemoryRouter>)
const reset = () => { h.loaded = []; h.role = "user"; h.access = null }

describe("OverlayHost", () => {
  it("?section=vms als Nutzer ohne Freigabe → Hinweis „Kein Zugriff“, Fenster wird nicht geladen", () => {
    reset(); h.access = user()
    const html = render("/projects?section=vms")
    expect(html).toContain('data-overlay-no-access="1"')
    expect(html).toContain("no_access.title")
    expect(html).toContain("no_access.text")
    expect(h.loaded).toEqual([])
  })

  it("?section=vms mit core.vms → Fenster wird (lazy) geladen, kein Hinweis", () => {
    reset(); h.access = user({ "core.vms": "use" })
    const html = render("/buddy?section=vms&tab=isos")
    expect(html).not.toContain("data-overlay-no-access")
    expect(h.loaded).toEqual(["vms"])
  })

  it("admin-Fenster für Nutzer gesperrt (llm, users)", () => {
    for (const id of ["llm", "users"]) {
      reset(); h.access = user({ "core.vms": "manage" })
      expect(render(`/media?section=${id}`)).toContain('data-overlay-no-access="1"')
      expect(h.loaded).toEqual([])
    }
  })

  it("Admin öffnet jedes Fenster, auch bevor die Freigaben geladen sind (Rolle reicht)", () => {
    reset(); h.role = "admin"; h.access = null
    expect(render("/vault?section=llm")).not.toContain("data-overlay-no-access")
    expect(h.loaded).toEqual(["llm"])
  })

  it("Nutzer, Freigaben noch nicht geladen → nichts (kein Aufblitzen des Hinweises)", () => {
    reset(); h.access = null
    expect(render("/projects?section=vms")).toBe("")
    expect(h.loaded).toEqual([])
  })

  it("unbekannte section → rendert nichts", () => {
    reset(); h.access = user()
    expect(render("/projects?section=gibtsnicht")).toBe("")
    expect(render("/projects?section=toString")).toBe("")
    expect(h.loaded).toEqual([])
  })

  it("ohne section → rendert nichts", () => {
    reset(); h.access = user()
    expect(render("/projects")).toBe("")
  })

  it("für alle freie Fenster (system, mcp, credentials) laden für Nutzer ohne Freigabe", () => {
    for (const id of ["system", "mcp", "credentials"]) {
      reset(); h.access = user()
      expect(render(`/admin?section=${id}`), id).not.toContain("data-overlay-no-access")
      expect(h.loaded).toEqual([id])
    }
  })
})
