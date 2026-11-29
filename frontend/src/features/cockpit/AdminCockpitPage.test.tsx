// Review-Welle 2, E7: Admin-Cockpit hat die Kachel „Standardmodell“; sie öffnet das Fenster „llm“.
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"

const openOverlay = vi.fn()
const tileProps: { onOpen?: () => void; model?: string } = {}
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("./CockpitTopbar", () => ({ CockpitTopbar: () => null }))
vi.mock("./admin/AdminHealthPanel", () => ({ AdminHealthPanel: () => null }))
vi.mock("@/features/access/AccessNotice", () => ({ AccessNotice: () => null }))
vi.mock("@/shared/brand/TileIcon", () => ({ TileIcon: () => null }))
vi.mock("@/features/overlays/useOverlay", () => ({ useOverlay: () => ({ overlay: null, requested: null, open: openOverlay, close: () => {} }) }))
vi.mock("./admin/useChatDefaultModel", () => ({ useChatDefaultModel: () => "openai/gpt-5" }))
vi.mock("./admin/DefaultModelTile", () => ({
  DefaultModelTile: (p: { onOpen: () => void; model?: string }) => {
    Object.assign(tileProps, p)
    return <span data-tile="default-model">{p.model}</span>
  },
}))
import { AdminCockpitPage } from "./AdminCockpitPage"

describe("AdminCockpitPage: Kachel Standardmodell", () => {
  it("rendert die Kachel mit dem aktuellen Chat-Standardmodell in der Betriebszentrale", () => {
    const out = renderToStaticMarkup(<MemoryRouter><AdminCockpitPage /></MemoryRouter>)
    expect(out).toContain('data-tile="default-model"')
    expect(out).toContain("openai/gpt-5")
    expect(out.indexOf("Betriebszentrale")).toBeLessThan(out.indexOf('data-tile="default-model"'))
  })
  it("Klick auf die Kachel öffnet das Fenster llm", () => {
    renderToStaticMarkup(<MemoryRouter><AdminCockpitPage /></MemoryRouter>)
    tileProps.onOpen!()
    expect(openOverlay).toHaveBeenCalledWith("llm")
  })
})
