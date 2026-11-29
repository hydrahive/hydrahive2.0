// Review-Welle 2, W2b/E4: Zahnfee-Fenster mit Reitern Auswertung + Einstellungen (?tab=).
import { renderToStaticMarkup } from "react-dom/server"
import type { ReactNode } from "react"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("./AdminOverlay", () => ({ AdminOverlay: ({ children }: { children: ReactNode }) => <div>{children}</div> }))
vi.mock("@/features/zahnfee/api", () => ({ zahnfeeApi: { briefing: () => new Promise(() => {}), run: () => new Promise(() => {}), config: () => new Promise(() => {}) } }))
vi.mock("@/features/zahnfee/ZahnfeeConfig", () => ({ ZahnfeeConfig: () => <div data-zahnfee-config="1" /> }))
import { ZahnfeeOverlay } from "./ZahnfeeOverlay"
import { parseZahnfeeTab } from "@/features/zahnfee/zahnfeeTabs"

const render = (url: string) =>
  renderToStaticMarkup(<MemoryRouter initialEntries={[url]}><ZahnfeeOverlay onClose={() => {}} /></MemoryRouter>)

describe("Zahnfee-Fenster (E4)", () => {
  it("Standard ist der Reiter Auswertung: Briefing + „Jetzt laufen lassen“", () => {
    const html = render("/dashboard?section=zahnfee")
    expect(html).toContain('data-zahnfee-briefing="1"')
    expect(html).toContain('data-zahnfee-run="1"')
    expect(html).toContain("briefing.run_now")
    expect(html).not.toContain("data-zahnfee-config")
  })

  it("?tab=einstellungen zeigt die Einstellungen", () => {
    const html = render("/dashboard?section=zahnfee&tab=einstellungen")
    expect(html).toContain('data-zahnfee-config="1"')
    expect(html).not.toContain("data-zahnfee-briefing")
  })

  it("beide Reiter sind beschriftet", () => {
    const html = render("/dashboard?section=zahnfee")
    expect(html).toContain("tabs.auswertung")
    expect(html).toContain("tabs.einstellungen")
  })

  it("unbekannter Reiter → Auswertung", () => {
    expect(parseZahnfeeTab("quatsch")).toBe("auswertung")
    expect(parseZahnfeeTab(null)).toBe("auswertung")
    expect(parseZahnfeeTab("einstellungen")).toBe("einstellungen")
  })
})
