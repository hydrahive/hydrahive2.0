// Spec docs/specs/blender-addon.md: Sperre sichtbar, Installieren nur wenn erlaubt, Entfernen wenn installiert.
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"
import type { BlenderStatus } from "./blenderApi"

const h = vi.hoisted(() => ({ status: null as unknown }))
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (k: string, o?: Record<string, unknown>) => (o ? `${k}:${JSON.stringify(o)}` : k) }),
}))
vi.mock("@/shared/api-client", () => ({ api: { get: vi.fn(), post: vi.fn() } }))
vi.mock("./useBlender", () => ({
  useBlender: () => ({ status: h.status, action: "install", phase: "idle", log: [], error: null,
    ask: () => {}, confirm: () => {}, close: () => {} }),
}))
import { BlenderCard } from "./BlenderCard"

const status = (over: Partial<BlenderStatus> = {}): BlenderStatus => ({
  installed: false, can_install: true, can_uninstall: false, blocked_reason: null,
  gpu: { name: "RTX 5060 Ti", vram_mib: 16311 }, min_vram_mib: 5000, free_bytes: 100 * 1024 ** 3,
  min_free_bytes: 6 * 1024 ** 3, download_bytes: 380 * 1024 ** 2, installed_bytes: 1100 * 1024 ** 2,
  running: false, running_action: "", ...over,
})
const render = (s: BlenderStatus) => { h.status = s; return renderToStaticMarkup(<BlenderCard />).replace(/&quot;/g, '"') }

describe("Karte 3D / Blender", () => {
  it("erlaubt die Installation auf passender Hardware", () => {
    const out = render(status())
    expect(out).toContain("blender.install")
    expect(out).not.toMatch(/<button[^>]*disabled=""/)
    expect(out).not.toContain("blender.blocked.")
  })
  it("sperrt den Knopf und nennt den Grund bei zu kleiner Karte", () => {
    const out = render(status({ can_install: false, blocked_reason: "vram_too_small", gpu: { name: "GTX 1650", vram_mib: 4096 } }))
    expect(out).toMatch(/<button[^>]*disabled=""/)
    expect(out).toContain("blender.blocked.vram_too_small")
    expect(out).toContain('"min":"5"')
  })
  it("sperrt ohne NVIDIA-Karte", () => {
    const out = render(status({ can_install: false, blocked_reason: "no_gpu", gpu: null }))
    expect(out).toMatch(/<button[^>]*disabled=""/)
    expect(out).toContain("blender.blocked.no_gpu")
    expect(out).toContain("blender.gpu_none")
  })
  it("zeigt bei installiertem Blender Entfernen statt Installieren", () => {
    const out = render(status({ installed: true, can_install: false, can_uninstall: true }))
    expect(out).toContain("blender.uninstall")
    expect(out).not.toContain("blender.install:")
  })
  it("sperrt, solange eine andere Installation läuft", () => {
    expect(render(status({ running: true, running_action: "install" }))).toMatch(/<button[^>]*disabled=""/)
  })
  it("weist auf die gemeinsame Grafikkarte hin", () => {
    expect(render(status())).toContain("blender.gpu_share")
  })
})
