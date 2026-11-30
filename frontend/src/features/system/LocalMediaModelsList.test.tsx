// Spec docs/specs/local-media-runtime.md §Zusatzmodelle: Laden nie ohne Lizenz-Häkchen und Größenbestätigung.
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"
import type { LocalMediaModel } from "./localMediaApi"

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (k: string, o?: Record<string, unknown>) => (o ? `${k}:${JSON.stringify(o)}` : k) }),
}))
vi.mock("@/shared/api-client", () => ({ api: { get: vi.fn(), post: vi.fn() } }))
import { LocalMediaModelsList } from "./LocalMediaModelsList"

const model = (over: Partial<LocalMediaModel> = {}): LocalMediaModel => ({
  id: "hunyuan3d-2.1", name: "Hunyuan3D 2.1", purpose: "3D-Werkstatt", size_bytes: 7365943290,
  license: "gilt NICHT in EU", state: "missing", ...over,
})
const noop = () => {}
const render = (models: LocalMediaModel[], accepted: Record<string, boolean> = {}, asking: LocalMediaModel | null = null) =>
  renderToStaticMarkup(
    <LocalMediaModelsList models={models} accepted={accepted} asking={asking} error={null} busy={false}
      onToggle={noop} onAsk={noop} onCancel={noop} onLoad={noop} />,
  ).replace(/&quot;/g, '"')

describe("Zusatzmodelle in der Local-Media-Karte", () => {
  it("zeigt Name, Größe in GB und den Lizenz-Text", () => {
    const out = render([model()])
    expect(out).toContain("Hunyuan3D 2.1")
    expect(out).toContain("6.9 GB")
    expect(out).toContain("gilt NICHT in EU")
  })
  it("Laden ist ohne Lizenz-Häkchen gesperrt", () => {
    expect(render([model()])).toMatch(/<button[^>]*disabled=""/)
  })
  it("Laden ist mit Häkchen frei", () => {
    expect(render([model()], { "hunyuan3d-2.1": true })).not.toMatch(/<button[^>]*disabled=""/)
  })
  it("Bestätigungsdialog nennt die Größe", () => {
    expect(render([model()], { "hunyuan3d-2.1": true }, model())).toContain('"size":"6.9 GB"')
  })
  it("vorhandenes Modell hat keinen Laden-Knopf", () => {
    const out = render([model({ state: "present" })])
    expect(out).not.toContain("<button")
    expect(out).toContain("local_media.models.present")
  })
  it("leerer Katalog: nichts anzeigen", () => {
    expect(render([])).toBe("")
  })
})
