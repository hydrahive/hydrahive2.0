// Review-Welle 2, E10: Begriffe vereinheitlicht; Module/Extensions/Plugins je ein Erklärsatz im Fensterkopf.
import { readFileSync } from "node:fs"
import { join } from "node:path"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it } from "vitest"
import { AdminOverlay } from "./AdminOverlay"
import { ADMIN_AREAS, OPS_LINKS } from "../adminCockpitLinks"

const L = join(__dirname, "../../../i18n/locales")
const json = (lang: string, ns: string) => JSON.parse(readFileSync(join(L, lang, `${ns}.json`), "utf8"))
const allStrings = (o: unknown): string[] =>
  typeof o === "string" ? [o] : o && typeof o === "object" ? Object.values(o).flatMap(allStrings) : []

describe("Begriffe (E10)", () => {
  it("de-Locales: „Zugangsdaten“ statt „Credentials“, „Modellkatalog“ statt „Modell-Catalog“", () => {
    for (const ns of ["credentials", "nav", "help", "llm", "projects", "skills"]) {
      const texts = allStrings(json("de", ns))
      expect(texts.filter((s) => /\bCredentials?\b/.test(s)), ns).toEqual([])
      expect(texts.filter((s) => s.includes("Modell-Catalog")), ns).toEqual([])
    }
    expect(json("de", "credentials").title).toBe("Zugangsdaten")
    expect(json("de", "llm").catalog.title).toBe("Modellkatalog")
    expect(json("en", "llm").catalog.title).toBe("Model catalog")
  })

  it("Admin-Kachel heißt „Zugangsdaten“", () => {
    const c = [...ADMIN_AREAS, ...OPS_LINKS].find((l) => l.path === "/credentials")
    expect(c?.title).toBe("Zugangsdaten")
  })

  it.each(["modules", "extensions", "plugins"])("%s: Erklärsatz de + en vorhanden", (ns) => {
    expect(json("de", ns).term_explainer.length).toBeGreaterThan(20)
    expect(json("en", ns).term_explainer.length).toBeGreaterThan(20)
  })

  it("Fensterkopf zeigt den Erklärsatz unter dem Titel", () => {
    const html = renderToStaticMarkup(<AdminOverlay title="Module" description="Erklärung" onClose={() => {}}>x</AdminOverlay>)
    expect(html).toMatch(/<h2[^>]*>Module<\/h2><p data-overlay-description="1"[^>]*>Erklärung<\/p>/)
    expect(renderToStaticMarkup(<AdminOverlay title="X" onClose={() => {}}>x</AdminOverlay>)).not.toContain("data-overlay-description")
  })

  it("Module-, Extensions- und Plugins-Fenster übergeben ihren Erklärsatz", () => {
    for (const f of ["ModulesOverlay", "ExtensionsOverlay", "PluginsOverlay"]) {
      expect(readFileSync(join(__dirname, `${f}.tsx`), "utf8"), f).toContain('description={t("term_explainer")}')
    }
  })
})
