// Modellstufen S4/S5 (Zieldokument erststart-modellstufen): Schritt 3 mit drei Karten Empfohlen/Günstig/Stark,
// „Alle Modelle …“ zum Aufklappen. Ohne DOM: statisch gerendert, Klicks über die Handler der React-Elemente.
import { isValidElement, type ReactElement, type ReactNode } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"
import de from "@/i18n/locales/de/setup.json"
import en from "@/i18n/locales/en/setup.json"

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (k: string, o?: Record<string, unknown>) => (o ? `${k}:${JSON.stringify(o)}` : k) }),
}))
vi.mock("@/i18n", () => ({ default: { hasResourceBundle: () => true, addResourceBundle: vi.fn() } }))
import { ModelStep } from "./SetupSteps"
import { preselectedModel, selectedTier, tierCards, type Recommendation } from "./setupLogic"
import { INITIAL_WIZARD, wizardReducer } from "./setupWizard"

// Werte wie aus dem Ersatz-Katalog des Backends (#849, test_ersatz_katalog_stufen_je_anbieter).
const ANTHROPIC: Recommendation = {
  provider_id: "anthropic", model: "claude-sonnet-5",
  tiers: { recommended: "claude-sonnet-5", budget: "claude-haiku-4-5", strong: "claude-opus-5-5" },
  candidates: ["claude-opus-5-5", "claude-sonnet-5", "claude-haiku-4-5", "claude-sonnet-4-6"],
}
const DEEPSEEK: Recommendation = {
  provider_id: "deepseek", model: "deepseek/deepseek-flash",
  tiers: { recommended: "deepseek/deepseek-flash", budget: null, strong: "deepseek/deepseek-v4-pro" },
  candidates: ["deepseek/deepseek-flash", "deepseek/deepseek-v4-pro"],
}

const step = (rec: Recommendation | null, model: string, onChange: (m: string) => void = () => {}) =>
  <ModelStep providerName="Anthropic" recommendation={rec} model={model} loading={false} onChange={onChange} />
const html = (rec: Recommendation | null, model: string) => renderToStaticMarkup(step(rec, model))
const card = (h: string, tier: string) => h.match(new RegExp(`<button[^>]*data-setup-tier="${tier}"[^>]*>[\\s\\S]*?</button>`))?.[0] ?? null

/** Alle Elemente des gerenderten Baums (Funktionskomponenten werden aufgerufen; Hooks sind gemockt). */
function elements(node: ReactNode): ReactElement[] {
  if (Array.isArray(node)) return node.flatMap(elements)
  if (!isValidElement(node)) return []
  const el = node as ReactElement<{ children?: ReactNode }>
  if (typeof el.type === "function") return [el, ...elements((el.type as (p: unknown) => ReactNode)(el.props))]
  return [el, ...elements(el.props.children)]
}
const clickCard = (rec: Recommendation, model: string, tier: string): string | undefined => {
  let picked: string | undefined
  const tree = (ModelStep as (p: unknown) => ReactNode)(step(rec, model, (m) => { picked = m }).props)
  const btn = elements(tree).find((e) => (e.props as Record<string, unknown>)["data-setup-tier"] === tier)
  ;(btn!.props as { onClick: () => void }).onClick()
  return picked
}

describe("ModelStep – drei Karten (S4)", () => {
  it("Karten in der Reihenfolge Empfohlen, Günstig, Stark, je mit Titel, Erklärsatz und Modell-ID klein darunter", () => {
    const h = html(ANTHROPIC, "claude-sonnet-5")
    expect(h).toContain('role="radiogroup"')
    const order = ["recommended", "budget", "strong"].map((t) => h.indexOf(`data-setup-tier="${t}"`))
    expect(order.every((i) => i > -1)).toBe(true)
    expect(order).toEqual([...order].sort((a, b) => a - b))
    for (const [tier, id] of [["recommended", "claude-sonnet-5"], ["budget", "claude-haiku-4-5"], ["strong", "claude-opus-5-5"]]) {
      const c = card(h, tier)!
      expect(c).toContain(`model.tiers.${tier}.title`)
      expect(c).toContain(`model.tiers.${tier}.text`)
      expect(c).toMatch(new RegExp(`<span[^>]*data-setup-tier-model="1"[^>]*>${id}</span>`))
      expect(c).toMatch(/font-mono text-\[10px\]/)
    }
  })
  it("Vorauswahl = Empfohlen: nur diese Karte ist gewählt (aria-checked), nie die starke", () => {
    const rec = wizardReducer({ ...INITIAL_WIZARD, step: "model" }, { type: "recommendation", recommendation: ANTHROPIC })
    expect(rec.model).toBe("claude-sonnet-5")
    expect(preselectedModel(ANTHROPIC)).toBe("claude-sonnet-5")
    const h = html(ANTHROPIC, rec.model)
    expect(card(h, "recommended")).toContain('aria-checked="true"')
    expect(card(h, "budget")).toContain('aria-checked="false"')
    expect(card(h, "strong")).toContain('aria-checked="false"')
  })
  it("Vorauswahl nimmt tiers.recommended, auch wenn model fehlt; ohne beides leer (freie Eingabe)", () => {
    expect(preselectedModel({ ...ANTHROPIC, model: null })).toBe("claude-sonnet-5")
    expect(preselectedModel({ provider_id: "x", model: null, candidates: [] })).toBe("")
  })
  it("Karte wechseln ändert das Modell (Günstig, dann Stark) und die Markierung wandert mit", () => {
    const picked = clickCard(ANTHROPIC, "claude-sonnet-5", "budget")
    expect(picked).toBe("claude-haiku-4-5")
    let s = wizardReducer({ ...INITIAL_WIZARD, step: "model", recommendation: ANTHROPIC, model: "claude-sonnet-5" }, { type: "set_model", model: picked! })
    expect(s.model).toBe("claude-haiku-4-5")
    expect(card(html(ANTHROPIC, s.model), "budget")).toContain('aria-checked="true"')
    expect(card(html(ANTHROPIC, s.model), "recommended")).toContain('aria-checked="false"')
    s = wizardReducer(s, { type: "set_model", model: clickCard(ANTHROPIC, s.model, "strong")! })
    expect(s.model).toBe("claude-opus-5-5")
  })
  it("fehlende Stufe wird nicht gezeigt (DeepSeek ohne Günstig)", () => {
    const h = html(DEEPSEEK, "deepseek/deepseek-flash")
    expect(card(h, "recommended")).not.toBeNull()
    expect(card(h, "strong")).not.toBeNull()
    expect(card(h, "budget")).toBeNull()
    expect(h).not.toContain("model.tiers.budget.title")
    expect(tierCards(DEEPSEEK).map((c) => c.tier)).toEqual(["recommended", "strong"])
  })
  it("ohne tiers (älterer Server) keine Karten, „Alle Modelle …“ ist offen", () => {
    const h = html({ provider_id: "x", model: "a", candidates: ["a", "b"] }, "a")
    expect(h).not.toContain("data-setup-tiers")
    expect(h).toMatch(/<details[^>]*open=""[^>]*data-setup-all-models="1"|<details[^>]*data-setup-all-models="1"[^>]*open=""/)
  })
  it("gleiche ID auf zwei Stufen ergibt nur eine Karte", () => {
    expect(tierCards({ provider_id: "x", model: "a", tiers: { recommended: "a", budget: "a", strong: "b" }, candidates: [] })
      .map((c) => c.tier)).toEqual(["recommended", "strong"])
  })
})

describe("ModelStep – „Alle Modelle …“ (S4/S5)", () => {
  const details = (h: string) => h.match(/<details[^>]*data-setup-all-models="1"[^>]*>/)?.[0] ?? ""
  it("mit Karten eingeklappt, enthält die bisherige Auswahl über alle candidates", () => {
    const h = html(ANTHROPIC, "claude-sonnet-5")
    expect(details(h)).not.toContain('open=""')
    expect(h).toContain("<summary")
    expect(h).toContain("model.all")
    expect(h).toContain('data-setup-model-select="1"')
    for (const id of ANTHROPIC.candidates) expect(h).toContain(`<option value="${id}"`)
    expect(h).toMatch(/<option value="claude-sonnet-5" selected="">claude-sonnet-5 \(model.recommended\)<\/option>/)
  })
  it("Modell aus der Liste gewählt: keine Karte markiert, „Alle Modelle …“ offen und nennt das Modell", () => {
    const h = html(ANTHROPIC, "claude-sonnet-4-6")
    expect(selectedTier(tierCards(ANTHROPIC), "claude-sonnet-4-6")).toBeNull()
    expect(h).not.toContain('aria-checked="true"')
    expect(details(h)).toContain('open=""')
    expect(h).toContain("model.all_selected:{&quot;model&quot;:&quot;claude-sonnet-4-6&quot;}")
    expect(h).toMatch(/<option value="claude-sonnet-4-6" selected="">/)
  })
  it("die Auswahl in „Alle Modelle …“ ändert das Modell (onChange des select)", () => {
    let picked = ""
    const tree = (ModelStep as (p: unknown) => ReactNode)(step(ANTHROPIC, "claude-sonnet-5", (m) => { picked = m }).props)
    const select = elements(tree).find((e) => (e.props as Record<string, unknown>)["data-setup-model-select"] === "1")!
    ;(select.props as { onChange: (e: { target: { value: string } }) => void }).onChange({ target: { value: "claude-sonnet-4-6" } })
    expect(picked).toBe("claude-sonnet-4-6")
  })
  it("ohne Empfehlung: Hinweis, keine Karten, freie Eingabe offen", () => {
    const h = html({ provider_id: "ollama", model: null, tiers: { recommended: null, budget: null, strong: null }, candidates: [] }, "")
    expect(h).toContain('data-setup-no-model="1"')
    expect(h).not.toContain("data-setup-tiers")
    expect(details(h)).toContain('open=""')
    expect(h).toContain('data-setup-model-input="1"')
  })
})

describe("Texte der Karten de + en", () => {
  it("Titel und Erklärsatz je Stufe in beiden Sprachen", () => {
    expect([de.model.tiers.recommended.title, de.model.tiers.budget.title, de.model.tiers.strong.title]).toEqual(["Empfohlen", "Günstig", "Stark (teuer)"])
    expect([en.model.tiers.recommended.title, en.model.tiers.budget.title, en.model.tiers.strong.title]).toEqual(["Recommended", "Budget", "Strong (expensive)"])
    for (const tier of ["recommended", "budget", "strong"] as const) {
      expect(de.model.tiers[tier].text.length).toBeGreaterThan(10)
      expect(en.model.tiers[tier].text.length).toBeGreaterThan(10)
    }
    expect([de.model.all, en.model.all]).toEqual(["Alle Modelle …", "All models …"])
  })
})
