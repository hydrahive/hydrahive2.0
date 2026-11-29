// Review-Welle 2, E7: Kachel „Standardmodell“ im Admin-Cockpit zeigt das Chat-Standardmodell, Klick öffnet das LLM-Fenster.
import { renderToStaticMarkup } from "react-dom/server"
import { isValidElement, type ReactElement, type ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("@/shared/brand/TileIcon", () => ({ TileIcon: () => null }))
import { DefaultModelTile } from "./DefaultModelTile"

const html = (model: string | undefined) => renderToStaticMarkup(<DefaultModelTile model={model} onOpen={() => {}} />)

describe("Admin-Cockpit: Kachel Standardmodell", () => {
  it("zeigt den Namen des gesetzten Chat-Standardmodells", () => {
    const out = html("anthropic/claude-sonnet-4-6")
    expect(out).toContain("cockpit_tile.title")
    expect(out).toContain("anthropic/claude-sonnet-4-6")
    expect(out).toContain('data-default-model="anthropic/claude-sonnet-4-6"')
  })
  it("ohne gesetztes Modell: Hinweis „nicht gesetzt“, beim Laden ein Platzhalter", () => {
    expect(html("")).toContain("cockpit_tile.none")
    expect(html(undefined)).toContain("…")
    expect(html(undefined)).not.toContain("cockpit_tile.none")
  })
  it("Klick ruft onOpen auf (AdminCockpitPage übergibt open(\"llm\"))", () => {
    const onOpen = vi.fn()
    const el = DefaultModelTile({ model: "x", onOpen }) as ReactElement<{ onClick: () => void; type: string; children?: ReactNode }>
    expect(isValidElement(el)).toBe(true)
    expect(el.type).toBe("button")
    el.props.onClick()
    expect(onOpen).toHaveBeenCalledTimes(1)
  })
})
