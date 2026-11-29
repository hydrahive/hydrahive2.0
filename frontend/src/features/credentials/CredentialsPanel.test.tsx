// Review-Welle 2, W2b/E2: ein Panel für Settings-Hub und Fenster; Admin-Teil (Extensions) nur für Admins.
import { renderToStaticMarkup } from "react-dom/server"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

const h = vi.hoisted(() => ({ rolle: "admin" }))
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("@/features/auth/useAuthStore", () => ({ useAuthStore: (sel: (s: { role: string }) => unknown) => sel({ role: h.rolle }) }))
vi.mock("./api", () => ({ credentialsApi: { list: () => new Promise(() => {}) } }))
vi.mock("./ExtensionCredentials", () => ({ ExtensionCredentials: () => <div data-ext-creds="1" /> }))
vi.mock("@/features/cockpit/admin/AdminOverlay", () => ({
  AdminOverlay: ({ children, eyebrow }: { children: ReactNode; eyebrow?: string }) => <div data-overlay-eyebrow={eyebrow ?? ""}>{children}</div>,
}))
import { CredentialsPanel } from "./CredentialsPanel"
import { CredentialsOverlay } from "@/features/cockpit/admin/CredentialsOverlay"
import { SETTINGS_GROUPS } from "@/features/settings/registry"

const panel = (role: string) => { h.rolle = role; return renderToStaticMarkup(<CredentialsPanel />) }
const overlay = (role: string) => { h.rolle = role; return renderToStaticMarkup(<CredentialsOverlay onClose={() => {}} />) }

describe("Zugangsdaten-Panel (E2)", () => {
  it("Nutzer: eigene HTTP-Zugangsdaten mit Neu-Knopf, kein Admin-Reiter", () => {
    const html = panel("user")
    expect(html).toContain('data-credentials-panel="1"')
    expect(html).toContain('data-credentials-new="1"')
    expect(html).toContain("tab_http")
    expect(html).not.toContain("data-credentials-admin-tab")
  })

  it("Admin: zusätzlich der Reiter Extensions", () => {
    expect(panel("admin")).toContain('data-credentials-admin-tab="1"')
  })

  it("Fenster rendert dasselbe Panel (für Nutzer und Admin identischer Inhalt)", () => {
    for (const role of ["user", "admin"]) {
      expect(overlay(role), role).toContain(panel(role))
    }
  })

  it("Fenster: Kennzeichen „Admin“ nur für Admins", () => {
    expect(overlay("admin")).toContain('data-overlay-eyebrow="Admin"')
    expect(overlay("user")).toContain('data-overlay-eyebrow=""')
  })

  it("Settings-Hub „Zugangsdaten“ nutzt das Panel", async () => {
    const group = SETTINGS_GROUPS.find((g) => g.id === "credentials")
    expect(group).toBeDefined()
    // lazy()-Komponente: Loader auflösen und prüfen, dass es das Panel ist.
    const lazyComp = group!.component as unknown as { _payload?: { _result?: () => Promise<{ default: unknown }> } }
    const load = lazyComp._payload?._result
    expect(typeof load).toBe("function")
    expect((await load!()).default).toBe(CredentialsPanel)
  })
})
