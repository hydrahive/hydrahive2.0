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
const setup = vi.hoisted(() => ({ status: null as null | { llm_ready: boolean; reason: string | null; is_admin: boolean; skipped: boolean } }))
vi.mock("@/features/setup/useSetupAutoOpen", () => ({ useSetupAutoOpen: () => ({ status: setup.status, openSetup: () => {} }) }))
vi.mock("@/i18n", () => ({ default: { hasResourceBundle: () => true, addResourceBundle: () => {} } }))
vi.mock("./useAreaPrefs", () => ({ useAreaPrefs: () => ({ last: {}, setActive: () => {} }) }))
import { StartDeskPage } from "./StartDeskPage"
import { afterEach } from "vitest"
afterEach(() => { setup.status = null })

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

// Erststart-Assistent E7: dauerhafter Hinweis, solange kein Sprachmodell eingerichtet ist.
describe("StartDeskPage – Hinweis „Noch kein Sprachmodell“ (E7)", () => {
  const st = (o: Partial<NonNullable<typeof setup.status>>) => ({ llm_ready: false, reason: "llm_no_config", is_admin: true, skipped: false, ...o })
  it("Admin: Hinweis mit Knopf „Jetzt einrichten“ vor der Suche, auch nach dem Überspringen", () => {
    for (const skipped of [false, true]) {
      setup.status = st({ skipped })
      const h = html()
      expect(h).toContain('data-setup-notice="admin"')
      expect(h).toMatch(/<button[^>]*data-setup-open="1"[^>]*>actions.setup_now<\/button>/)
      expect(h).toContain("notice.admin")
      expect(h.indexOf("data-setup-notice")).toBeLessThan(h.indexOf('aria-label="App suchen"'))
    }
  })
  it("Nicht-Admin: Hinweis ohne Knopf, Text notice.user", () => {
    setup.status = st({ is_admin: false })
    const h = html()
    expect(h).toContain('data-setup-notice="user"')
    expect(h).toContain("notice.user")
    expect(h).not.toContain("data-setup-open")
  })
  it("mit Sprachmodell oder ohne geladenen Status: kein Hinweis, Buddy-Knopf normal", () => {
    for (const s of [st({ llm_ready: true, reason: null }), null]) {
      setup.status = s
      const h = html()
      expect(h).not.toContain("data-setup-notice")
      expect(h).not.toContain("data-buddy-no-llm")
    }
  })
  it("ohne Sprachmodell sagt der Buddy-Knopf das, statt Hilfe zu versprechen", () => {
    setup.status = st({ is_admin: false })
    const h = html()
    expect(h).toContain('data-buddy-no-llm="1"')
    expect(h).toContain("buddy.unavailable")
    expect(h).not.toContain("Einfach fragen")
  })
})
