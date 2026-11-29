// docs/specs/startdesktop.md: Startseite – Begrüßung, Suche, Buddy-Knopf, Bereichs-Kacheln.
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import type { LucideIcon } from "lucide-react"

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("@/features/cockpit/CockpitTopbar", () => ({ CockpitTopbar: () => <header data-topbar="1" /> }))
vi.mock("@/features/auth/useAuthStore", () => ({ useAuthStore: (sel: (s: { username: string }) => unknown) => sel({ username: "till" }) }))
const { I, extra } = vi.hoisted(() => ({ I: (() => null) as unknown as LucideIcon, extra: [] as string[] }))
vi.mock("./useAreas", async () => {
  const { fillAreas } = await import("./areaLogic")
  const items = () => ["/storyteller", "/notizbuch", "/studio", "/projects", "/office", ...extra].map((p) => ({ path: p, icon: I, labelKey: p.slice(1), group: "working" }))
  return { useAreas: () => ({ areas: fillAreas(items(), true), label: (i: { labelKey: string }) => i.labelKey }) }
})
vi.mock("@/features/setup/useSetupAutoOpen", () => ({ useSetupAutoOpen: () => {} }))
vi.mock("./useAreaPrefs", () => ({ useAreaPrefs: () => ({ last: {}, setActive: () => {} }) }))
import { StartDeskPage } from "./StartDeskPage"

const html = () => renderToStaticMarkup(<MemoryRouter><StartDeskPage /></MemoryRouter>)

describe("StartDeskPage", () => {
  it("zeigt die Bereichs-Leiste und begrüßt mit Namen", () => {
    const h = html()
    expect(h).toContain('data-topbar="1"')
    expect(h).toMatch(/<h1[^>]*>[^<]*, till<\/h1>/)
  })
  it("hat eine App-Suche mit Beschriftung", () => {
    expect(html()).toMatch(/<input[^>]*aria-label="App suchen"/)
  })
  it("Buddy-Knopf mit Bild und Beschriftung steht vor den Bereichs-Kacheln", () => {
    const h = html()
    const buddy = h.indexOf('aria-label="Mit Buddy sprechen"')
    const firstArea = h.indexOf("Medienstudio")
    expect(buddy).toBeGreaterThan(-1)
    expect(buddy).toBeLessThan(firstArea)
    // Neues Banner mit der bunten Hydra (rechts, Köpfe vollständig) – Till 27.10.: Köpfe waren abgeschnitten.
    expect(h).toContain('src="/startdesk/buddy-banner.webp"')
    expect(h).toMatch(/src="\/startdesk\/buddy-banner.webp"[^>]*class="[^"]*object-\[75%_50%\]/)
  })
  it("eine Kachel je gefülltem Bereich, mit Anzahl der Apps", () => {
    const h = html()
    for (const t of ["Medienstudio", "Schreibbüro", "Arbeiten mit Agenten"]) expect(h).toContain(t)
    expect(h).not.toContain("Freizeit")
    const tile = (id: string) => h.match(new RegExp(`<button[^>]*data-area-tile="${id}"[^>]*>([\\s\\S]*?)</button>`))![1]
    const count = (id: string) => tile(id).match(/<span[^>]*rounded-full[^>]*>(\d+)<\/span>/)![1]
    expect([count("medien"), count("schreiben"), count("agenten")]).toEqual(["1", "2", "2"])
  })
  it("Kacheln und Buddy-Knopf sind Knöpfe (type=button)", () => {
    const h = html()
    expect([...h.matchAll(/<button[^>]*data-area-tile="[a-z-]+"[^>]*>/g)].every((m) => m[0].includes('type="button"'))).toBe(true)
    expect(h).toMatch(/<button[^>]*type="button"[^>]*aria-label="Mit Buddy sprechen"|<button[^>]*aria-label="Mit Buddy sprechen"[^>]*type="button"/)
  })

  // Task 0dda5420, Etappe Startseite: Tills bunte Hydra als Maskottchen.
  it("jede Bereichs-Kachel zeigt einen Hydra-Kopf als Deko (ohne Alternativtext)", () => {
    const h = html()
    for (const [id, kopf] of [["medien", "kopf-3-orange"], ["schreiben", "kopf-5-brille"], ["agenten", "kopf-2-lila"]]) {
      const tile = h.match(new RegExp(`<button[^>]*data-area-tile="${id}"[^>]*>([\\s\\S]*?)</button>`))![1]
      expect(tile).toMatch(new RegExp(`<img[^>]*src="/startdesk/koepfe/${kopf}.webp"[^>]*>`))
      expect(tile).toMatch(/<img[^>]*alt=""[^>]*aria-hidden="true"|<img[^>]*aria-hidden="true"[^>]*alt=""/)
      expect(tile).toMatch(/<img[^>]*loading="lazy"/)
    }
  })
  // Review-Welle 2, E8: Kachel „Weitere“ nur, wenn ein Modul wirklich keinen Bereich hat.
  it("ohne unbekannte Module keine Kachel „Weitere“ (Büro zählt zu den Agenten)", () => {
    extra.length = 0
    expect(html()).not.toContain('data-area-tile="weitere"')
  })
  it("mit einem Modul ohne Bereich erscheint die Kachel „Weitere“", () => {
    extra.splice(0, extra.length, "/unbekanntesmodul")
    try {
      expect(html()).toContain('data-area-tile="weitere"')
    } finally { extra.length = 0 }
  })
  it("Begrüßung mit der ganzen Hydra", () => {
    expect(html()).toMatch(/<img[^>]*src="\/startdesk\/koepfe\/hydra-voll.webp"/)
  })
})
