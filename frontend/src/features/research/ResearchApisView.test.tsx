// Review-Welle 3, W3c (R9): Recherche-Quellen als Admin-Fenster, Kachel neben „Modelle“, Texte de + en.
import { readFileSync } from "node:fs"
import { join } from "node:path"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"
import de from "@/i18n/locales/de/research.json"
import en from "@/i18n/locales/en/research.json"
import deNav from "@/i18n/locales/de/nav.json"
import enNav from "@/i18n/locales/en/nav.json"
import type { ResearchApiPublic } from "./api"

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (k: string, o?: Record<string, unknown>) => (o ? `${k}:${JSON.stringify(o)}` : k) }),
}))
vi.mock("@/shared/api-client", () => ({ api: { get: vi.fn(), patch: vi.fn(), post: vi.fn() } }))
vi.mock("@/i18n", () => ({ default: { hasResourceBundle: () => true, addResourceBundle: vi.fn() } }))
import { ResearchApisList } from "./ResearchApisView"
import { CATEGORY_ORDER } from "./api"
import { ADMIN_AREAS, OPS_LINKS } from "@/features/cockpit/adminCockpitLinks"
import { overlayForPath, OVERLAYS } from "@/features/overlays/registry"
import { overlayPathVisible } from "@/features/overlays/overlayAccess"

const keys = (o: unknown, p = ""): string[] =>
  typeof o === "string" ? [p] : o && typeof o === "object"
    ? Object.entries(o).flatMap(([k, v]) => keys(v, p ? `${p}.${k}` : k)) : []

const quelle = (over: Partial<ResearchApiPublic>): ResearchApiPublic => ({
  id: "pubmed", name: "PubMed", category: "literatur", base_url: "", url_pattern: "", docs_url: "https://x",
  description: "Studien", needs_key: false, auth_type: "none", auth_param: "", polite_email_param: "",
  rate_limit: "", enabled: true, has_key: false, ...over,
})
const html = (apis: ResearchApiPublic[] | null, error: string | null = null) =>
  renderToStaticMarkup(<ResearchApisList apis={apis} error={error} onChange={() => {}} />)

describe("Recherche-Quellen: Fenster und Kachel (R9)", () => {
  it("Fenster research-apis ist nur für Admins (wie require_admin im Backend)", () => {
    expect(OVERLAYS["research-apis"].access).toBe("admin")
    expect(overlayPathVisible("/research-apis", "admin", null)).toBe(true)
    expect(overlayPathVisible("/research-apis", "user", null)).toBe(false)
  })

  it("Kachel steht im Admin-Cockpit direkt neben „LLM“ (Modelle) und öffnet das Fenster", () => {
    const pfade = OPS_LINKS.map((l) => l.path)
    expect(pfade.indexOf("/research-apis")).toBe(pfade.indexOf("/llm") + 1)
    const kachel = OPS_LINKS.find((l) => l.path === "/research-apis")!
    expect(overlayForPath(kachel.path, kachel.id)).toBe("research-apis")
    expect(kachel.titleKey).toBe("items.research_apis")
    expect(ADMIN_AREAS.map((l) => l.path)).not.toContain("/research-apis")
  })

  it("Cockpit zeigt den übersetzten Kachelnamen (titleKey)", () => {
    const src = readFileSync(join(__dirname, "../cockpit/AdminCockpitPage.tsx"), "utf8")
    expect(src).toContain("item.titleKey ? t(item.titleKey) : item.title")
  })

  it("Texte de + en: gleiche Schlüssel, Kachelname in nav, Kategorien vollständig", () => {
    expect(keys(en).sort()).toEqual(keys(de).sort())
    expect(de.title).toBe("Recherche-Quellen")
    expect(en.title).toBe("Research sources")
    expect(deNav.items.research_apis).toBe("Recherche-Quellen")
    expect(enNav.items.research_apis).toBe("Research sources")
    for (const c of CATEGORY_ORDER) {
      expect(de.categories[c], c).toBeTruthy()
      expect(en.categories[c], c).toBeTruthy()
    }
  })

  it("Ansicht hat keine festen deutschen Texte mehr", () => {
    const src = readFileSync(join(__dirname, "ResearchApisView.tsx"), "utf8")
    for (const alt of ["Key nötig", "Forschungs-APIs", "Speichern<", "Literatur & Studien", "nur für Admins"]) {
      expect(src, alt).not.toContain(alt)
    }
  })
})

describe("Recherche-Quellen: Darstellung", () => {
  it("lädt noch → Platzhalter", () => {
    expect(html(null)).toContain('data-research-loading="1"')
  })
  it("Ladefehler → Text mit Ursache statt still leer", () => {
    const out = html(null, "HTTP 500")
    expect(out).toContain('data-research-load-error="1"')
    expect(out).toContain("load_error")
    expect(out).toContain("HTTP 500")
  })
  it("leer → Hinweis", () => {
    expect(html([])).toContain("empty")
  })
  it("Quellen nach Kategorie in fester Reihenfolge, Schlüssel-Status sichtbar", () => {
    const out = html([
      quelle({ id: "ct", name: "ClinicalTrials", category: "studien" }),
      quelle({ id: "pubmed", name: "PubMed", category: "literatur" }),
      quelle({ id: "drugbank", name: "DrugBank", category: "medikamente", needs_key: true, auth_type: "header" }),
    ])
    expect([...out.matchAll(/data-research-category="([^"]+)"/g)].map((m) => m[1])).toEqual(["literatur", "medikamente", "studien"])
    expect(out).toContain("categories.literatur")
    expect(out).toContain("key_needed")
    expect(out).toContain('type="password"')
    expect(out.match(/data-research-api=/g)).toHaveLength(3)
  })
})
