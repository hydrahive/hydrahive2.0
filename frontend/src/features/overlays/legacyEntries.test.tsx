// Review-Welle 2, W2b (vms, llm, plugins, extensions): die alten Seiten sind gelöscht,
// ihre Adressen öffnen nur noch das Fenster. Geprüft wird die ganze Kette:
// Route in App.tsx → OverlayEntry-Ziel → OverlayHost lädt genau dieses Fenster (bzw. Hinweis „Kein Zugriff“).
import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter, Route, Routes } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"

const h = vi.hoisted(() => ({
  access: null as null | { admin: boolean; capabilities: Record<string, string>; declared: string[]; groups: [] },
  role: "user" as string | null,
  /** Alle je aufgerufenen Fenster-Lader (der Host merkt sich lazy-Komponenten, daher kumuliert). */
  loaded: new Set<string>(),
  store: new Map<string, string>(),
}))
vi.stubGlobal("sessionStorage", {
  getItem: (k: string) => h.store.get(k) ?? null,
  setItem: (k: string, v: string) => { h.store.set(k, v) },
  removeItem: (k: string) => { h.store.delete(k) },
})
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("@/features/access/useMyAccess", () => ({ useMyAccess: () => h.access }))
vi.mock("@/features/auth/useAuthStore", () => ({ useAuthStore: (sel: (s: { role: string | null }) => unknown) => sel({ role: h.role }) }))
// <Navigate> springt erst nach dem Zeichnen – beim statischen Rendern das Ziel ausgeben.
vi.mock("react-router-dom", async (orig) => ({
  ...(await orig<typeof import("react-router-dom")>()),
  Navigate: ({ to, replace }: { to: string; replace?: boolean }) => <p data-ziel={to} data-replace={String(Boolean(replace))} />,
}))
vi.mock("./registry", async (orig) => {
  const real = await orig<typeof import("./registry")>()
  // Echte Zugriffsregeln, Lader protokollieren nur (kein Fenster-Import beim Rendern).
  const fake = Object.fromEntries(Object.entries(real.OVERLAYS).map(([id, def]) => [id, {
    ...def,
    load: () => { h.loaded.add(id); return new Promise(() => {}) },
  }]))
  return { ...real, OVERLAYS: fake }
})
import { OverlayEntry } from "./OverlayEntry"
import { OverlayHost } from "./OverlayHost"
import type { OverlayId } from "./registry"

type Access = NonNullable<typeof h.access>
const ADMIN: Access = { admin: true, capabilities: {}, declared: [], groups: [] }
const user = (caps: Record<string, string> = {}): Access => ({ admin: false, capabilities: caps, declared: ["core.vms"], groups: [] })

const APP = readFileSync(resolve(__dirname, "../../App.tsx"), "utf8")

/** Element der Route `path` in App.tsx (eine Zeile). */
function routeElement(path: string): string | null {
  const m = APP.match(new RegExp(`<Route path="${path.replace(/\//g, "\\/")}" element=\\{(.*)\\} />`))
  return m ? m[1] : null
}

/** Ziel, auf das der Einstieg `id` (mit Standard-Reiter `tab`) die Adresse `url` umleitet (immer replace). */
function entryTarget(url: string, id: OverlayId, tab?: string): string {
  const out = renderToStaticMarkup(
    <MemoryRouter initialEntries={[url]}><Routes><Route path="*" element={<OverlayEntry id={id} tab={tab} />} /></Routes></MemoryRouter>,
  )
  expect(out).toContain('data-replace="true"')
  return (out.match(/data-ziel="([^"]*)"/)?.[1] ?? "").replace(/&amp;/g, "&")
}

/** Rendert den Host am Ziel. */
function host(url: string): string {
  return renderToStaticMarkup(<MemoryRouter initialEntries={[url]}><OverlayHost /></MemoryRouter>)
}

/** Host öffnet am Ziel das Fenster `id` (lazy, noch ladend → leer), keinen Hinweis. */
function expectWindow(url: string, id: OverlayId) {
  expect(new URLSearchParams(url.split("?")[1]).get("section")).toBe(id)
  const html = host(url)
  expect(html).not.toContain("data-overlay-no-access")
  expect(html).toBe("")
  expect(h.loaded.has(id)).toBe(true)
}

/** Host zeigt am Ziel den Hinweis „Kein Zugriff“. */
function expectNoAccess(url: string) {
  const html = host(url)
  expect(html).toContain('data-overlay-no-access="1"')
  expect(html).toContain("no_access.title")
}

const REGISTRY = readFileSync(resolve(__dirname, "registry.ts"), "utf8")

/** Der Lader des Fensters `id` im Register importiert genau diese Fenster-Komponente. */
function expectLoader(id: OverlayId, name: string) {
  const lines = REGISTRY.split("\n")
  const at = lines.findIndex((l) => l.startsWith(`  ${id}: {`) || l.startsWith(`  "${id}": {`))
  expect(at).toBeGreaterThan(-1)
  const entry = lines.slice(at, at + 2).join("\n")
  expect(entry).toContain(`import("@/features/cockpit/admin/${name}"), "${name}")`)
}

beforeEach(() => { h.store.clear(); h.access = null; h.role = "user" })

describe("Einstieg /vms (W2b)", () => {
  it("Route vms ist ein OverlayEntry id=vms, die Seite VMsPage gibt es nicht mehr", () => {
    expect(routeElement("vms")).toBe('<OverlayEntry id="vms" />')
    expect(APP).not.toMatch(/VMsPage/)
  })

  it("/vms?tab=x → section=vms öffnet das VM-Fenster (Admin), Lader liefert VMsOverlay", () => {
    const ziel = entryTarget("/vms?tab=x", "vms")
    expect(ziel).toBe("/dashboard?section=vms&tab=x")
    h.access = ADMIN; h.role = "admin"
    expectWindow(ziel, "vms")
    expectLoader("vms", "VMsOverlay")
  })

  it("/vms öffnet das Fenster für Nutzer mit Freigabe core.vms, ohne Freigabe kommt „Kein Zugriff“", () => {
    h.access = user({ "core.vms": "use" })
    expectWindow(entryTarget("/vms", "vms"), "vms")
    h.access = user()
    expectNoAccess(entryTarget("/vms", "vms"))
  })
})

describe("Einstieg /llm und /llm/catalog (W2b)", () => {
  it("Routen sind OverlayEntry id=llm (Katalog mit tab=catalog), LlmPage/CatalogPage gibt es nicht mehr", () => {
    expect(routeElement("llm")).toBe('<OverlayEntry id="llm" />')
    expect(routeElement("llm/catalog")).toBe('<OverlayEntry id="llm" tab="catalog" />')
    expect(APP).not.toMatch(/LlmPage|CatalogPage/)
  })

  it("/llm öffnet als Admin das Fenster KI-Modelle, Lader liefert LlmOverlay", () => {
    h.access = ADMIN; h.role = "admin"
    const ziel = entryTarget("/llm", "llm")
    expect(ziel).toBe("/dashboard?section=llm")
    expectWindow(ziel, "llm")
    expectLoader("llm", "LlmOverlay")
  })

  it("/llm/catalog → Reiter catalog; altes Lesezeichen /llm?tab=templates&template=x bleibt erhalten", () => {
    h.access = ADMIN; h.role = "admin"
    const katalog = entryTarget("/llm/catalog", "llm", "catalog")
    expect(katalog).toBe("/dashboard?section=llm&tab=catalog")
    expectWindow(katalog, "llm")
    expect(entryTarget("/llm?tab=templates&template=projekt-master", "llm"))
      .toBe("/dashboard?section=llm&tab=templates&template=projekt-master")
  })

  it("Nicht-Admin auf /llm und /llm/catalog → Hinweis „Kein Zugriff“ (OverlayNoAccess), Fenster wird nicht geladen", () => {
    h.access = user({ "core.vms": "use" })
    h.loaded.delete("llm")
    expectNoAccess(entryTarget("/llm", "llm"))
    expectNoAccess(entryTarget("/llm/catalog", "llm", "catalog"))
    expect(h.loaded.has("llm")).toBe(false)
  })
})

describe("Einstieg /plugins (W2b)", () => {
  it("Route plugins ist ein OverlayEntry id=plugins, PluginsPage gibt es nicht mehr", () => {
    expect(routeElement("plugins")).toBe('<OverlayEntry id="plugins" />')
    expect(APP).not.toMatch(/PluginsPage/)
  })

  it("/plugins öffnet als Admin das Plugin-Fenster, Lader liefert PluginsOverlay", () => {
    h.access = ADMIN; h.role = "admin"
    const ziel = entryTarget("/plugins", "plugins")
    expect(ziel).toBe("/dashboard?section=plugins")
    expectWindow(ziel, "plugins")
    expectLoader("plugins", "PluginsOverlay")
  })

  it("Nicht-Admin auf /plugins → Hinweis „Kein Zugriff“ (vorher AdminGuard)", () => {
    h.access = user({ "core.vms": "use" })
    expectNoAccess(entryTarget("/plugins", "plugins"))
  })
})

describe("Einstieg /extensions (W2b)", () => {
  it("Route extensions ist ein OverlayEntry id=extensions, ExtensionsPage gibt es nicht mehr", () => {
    expect(routeElement("extensions")).toBe('<OverlayEntry id="extensions" />')
    expect(APP).not.toMatch(/ExtensionsPage/)
  })

  it("/extensions öffnet als Admin das Extensions-Fenster, Lader liefert ExtensionsOverlay", () => {
    h.access = ADMIN; h.role = "admin"
    const ziel = entryTarget("/extensions", "extensions")
    expect(ziel).toBe("/dashboard?section=extensions")
    expectWindow(ziel, "extensions")
    expectLoader("extensions", "ExtensionsOverlay")
  })

  it("Nicht-Admin auf /extensions → Hinweis „Kein Zugriff“ (vorher AdminGuard)", () => {
    h.access = user({ "core.vms": "use" })
    expectNoAccess(entryTarget("/extensions", "extensions"))
  })
})

describe("Fenster research-apis (Welle 3, W3c, R9)", () => {
  it("Route research-apis ist ein OverlayEntry id=research-apis", () => {
    expect(routeElement("research-apis")).toBe('<OverlayEntry id="research-apis" />')
  })

  it("/research-apis → ?section=research-apis öffnet als Admin das Fenster, Lader liefert ResearchApisOverlay (lazy)", () => {
    h.access = ADMIN; h.role = "admin"
    const ziel = entryTarget("/research-apis", "research-apis")
    expect(ziel).toBe("/dashboard?section=research-apis")
    expectWindow(ziel, "research-apis")
    expect(REGISTRY).toContain('import("@/features/research/ResearchApisOverlay"), "ResearchApisOverlay")')
  })

  it("Nicht-Admin (auch mit Freigaben) per Adresse → „Kein Zugriff“, Fenster wird nicht geladen", () => {
    h.access = user({ "core.vms": "manage", "core.containers": "manage", "core.federation": "manage" })
    h.loaded.delete("research-apis")
    expectNoAccess(entryTarget("/research-apis", "research-apis"))
    expectNoAccess("/admin?section=research-apis")
    expect(h.loaded.has("research-apis")).toBe(false)
  })
})
