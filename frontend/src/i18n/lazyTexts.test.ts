// Review-Welle 3, W3c: Texte lazy geladener Fenster kommen mit ihrem Chunk, nicht ins Start-Bundle.
import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it, vi } from "vitest"

const h = vi.hoisted(() => ({ bundles: new Map<string, unknown>(), add: vi.fn() }))
vi.mock("@/i18n", () => ({
  default: {
    hasResourceBundle: (l: string, ns: string) => h.bundles.has(`${l}/${ns}`),
    addResourceBundle: (l: string, ns: string, b: unknown, ...rest: unknown[]) => { h.add(l, ns, b, ...rest); h.bundles.set(`${l}/${ns}`, b) },
  },
}))
import { registerLazyTexts } from "./lazyTexts"

describe("registerLazyTexts", () => {
  it("registriert de + en einmal; vorhandene Bundles bleiben unangetastet", () => {
    h.bundles.set("en/x", { a: "modul" })
    registerLazyTexts("x", { de: { a: "de" }, en: { a: "en" } })
    expect(h.add.mock.calls).toEqual([["de", "x", { a: "de" }, true, false]])
    registerLazyTexts("x", { de: { a: "neu" }, en: { a: "neu" } })
    expect(h.add).toHaveBeenCalledTimes(1)
  })

  it("research und dataminingIndex stehen NICHT in den Start-Locales (Bundle-Budget)", () => {
    for (const f of ["locales-de.ts", "locales-en.ts"]) {
      const src = readFileSync(join(__dirname, f), "utf8")
      expect(src, f).not.toMatch(/research\.json|dataminingIndex\.json/)
    }
  })
})
