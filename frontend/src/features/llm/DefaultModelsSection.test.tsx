// Review-Welle 2, E7: Abschnitt „Standardmodell“ – Überschrift und ein Satz zum Chat-Standardmodell, der stimmt.
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"
import deLlm from "@/i18n/locales/de/llm.json"
import enLlm from "@/i18n/locales/en/llm.json"

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string, o?: { model?: string }) => o?.model ? `${k}:${o.model}` : k }) }))
vi.mock("./api", () => ({ llmApi: {}, llmModelsApi: { byModality: () => new Promise(() => {}), media: () => new Promise(() => {}) } }))
vi.mock("./ModelSelect", () => ({ ModelSelect: () => null }))
vi.mock("./MediaModelSelect", () => ({ MediaModelSelect: () => null }))
import { DefaultModelsSection } from "./DefaultModelsSection"
import type { LlmConfig } from "./api"

const cfg = (default_model: string): LlmConfig => ({ providers: [], default_model, embed_model: "", media_models: {} })
const html = (m: string) => renderToStaticMarkup(<DefaultModelsSection config={cfg(m)} onSaved={() => {}} />)

describe("DefaultModelsSection: Standardmodell", () => {
  it("Überschrift heißt „Standardmodell“ (de) bzw. „Default model“ (en)", () => {
    expect(html("x")).toContain("default_models.title")
    expect(deLlm.default_models.title).toBe("Standardmodell")
    expect(enLlm.default_models.title).toBe("Default model")
  })
  it("zeigt das gesetzte Chat-Standardmodell statt des alten Hinweises chat_moved", () => {
    const out = html("anthropic/claude-sonnet-4-6")
    expect(out).toContain("default_models.chat_current:anthropic/claude-sonnet-4-6")
    expect(out).not.toContain("chat_moved")
    expect("chat_moved" in deLlm.default_models).toBe(false)
    expect("chat_moved" in enLlm.default_models).toBe(false)
  })
  it("ohne Chat-Standardmodell: Hinweis „noch nicht gesetzt“", () => {
    expect(html("")).toContain("default_models.chat_unset")
  })
})
