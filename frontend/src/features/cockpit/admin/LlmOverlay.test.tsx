// Plan docs/plans/admin-luecken-schliessen.md, Task 3: Bild-/Video-Dienste auch im Admin-Fenster KI-Modelle.
import { renderToStaticMarkup } from "react-dom/server"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("./AdminOverlay", () => ({ AdminOverlay: ({ children }: { children: ReactNode }) => <div>{children}</div> }))
vi.mock("@/features/llm/AnthropicUsageCard", () => ({ AnthropicUsageCard: () => <div data-testid="anthropic-usage" /> }))
vi.mock("@/features/llm/DefaultModelsSection", () => ({ DefaultModelsSection: () => <div data-testid="default-models" /> }))
vi.mock("@/features/llm/MediaBackendsSection", () => ({ MediaBackendsSection: () => <div data-testid="media-backends" /> }))
const cfg = vi.hoisted(() => ({ ready: true, pending: false }))
// Statisches Rendern führt keine Effekte aus (getConfig antwortet nie). `ready` simuliert „schon geladen“:
// nur der erste useState(null) je Rendern – das ist `loaded` im Fenster – bekommt eine geladene (leere) Konfiguration.
vi.mock("@/features/llm/api", () => ({ llmApi: { getConfig: () => new Promise(() => {}) } }))
vi.mock("react", async (orig) => {
  const real = await orig<typeof import("react")>()
  const useState = ((init: unknown) => {
    if (init === null && cfg.pending) {
      cfg.pending = false
      if (cfg.ready) return real.useState<unknown>({ providers: [], default_model: "", embed_model: "", media_models: {} })
    }
    return real.useState(init)
  }) as typeof real.useState
  return { ...real, useState }
})
vi.mock("@/features/llm/CatalogTab", () => ({ CatalogTab: () => <div data-testid="catalog-tab" /> }))
vi.mock("@/features/llm/templates/TemplatesTab", () => ({ TemplatesTab: () => <div data-testid="templates-tab" /> }))
import { beforeEach } from "vitest"
import { MemoryRouter } from "react-router-dom"
import { LlmOverlay } from "./LlmOverlay"

function render(url = "/admin?section=llm") {
  cfg.pending = true
  return renderToStaticMarkup(<MemoryRouter initialEntries={[url]}><LlmOverlay onClose={() => {}} /></MemoryRouter>)
}

describe("Admin-Fenster KI-Modelle", () => {
  beforeEach(() => { cfg.ready = true })

  it("enthält den Abschnitt Bild-/Video-Dienste nach den Standard-Modellen", () => {
    const html = render()
    expect(html).toContain('data-testid="media-backends"')
    expect(html.indexOf("default-models")).toBeLessThan(html.indexOf("media-backends"))
  })

  // Review-Welle 2, E7: Standardmodell ist der erste Abschnitt im Reiter Anbieter.
  it("Standardmodell steht als erster Abschnitt vor Nutzung, Anbietern und Diensten", () => {
    const html = render()
    const first = html.indexOf("default-models")
    expect(first).toBeGreaterThan(-1)
    expect(first).toBeLessThan(html.indexOf("anthropic-usage"))
    expect(first).toBeLessThan(html.indexOf("providers.title"))
  })

  it("hat die Reiter Anbieter, Agenten-Templates und Modellkatalog, Start auf Anbieter", () => {
    const html = render()
    expect(html).toContain("tabs.providers")
    expect(html).toContain("tabs.templates")
    expect(html).toContain("tabs.catalog")
    expect(html).not.toContain('data-testid="templates-tab"')
    expect(html).not.toContain('data-testid="catalog-tab"')
  })

  it("?tab=catalog zeigt den Modellkatalog (früher Seite /llm/catalog)", () => {
    const html = render("/dashboard?section=llm&tab=catalog")
    expect(html).toContain('data-testid="catalog-tab"')
    expect(html).not.toContain('data-testid="default-models"')
  })

  it("solange die Einstellungen nicht geladen sind, nichts zeigen, was speichern könnte (Schutz vom 20.10.2026)", () => {
    cfg.ready = false
    const html = render()
    expect(html).toContain("data-llm-loading")
    expect(html).not.toContain('data-testid="default-models"')
    expect(html).not.toContain("providers.title")
  })

  it("Link aus einem Hinweis öffnet direkt den Reiter Agenten-Templates", () => {
    expect(render("/admin?section=llm&tab=templates&template=projekt-master")).toContain('data-testid="templates-tab"')
  })
})
