// Erststart-Assistent E6: Ablauf PUT /api/llm (erst GET) → Empfehlung → PUT /api/llm/default/chat → POST /api/llm/test.
import { describe, expect, it, vi } from "vitest"
vi.mock("@/shared/api-client", () => ({ api: { get: vi.fn(), put: vi.fn(), post: vi.fn(), delete: vi.fn() } }))
import type { LlmConfig } from "@/features/llm/api"
import { applyModel, loadRecommendation, runTest, saveProvider, type SetupDeps } from "./setupFlow"

function fakeDeps(over: Partial<SetupDeps> = {}) {
  const calls: string[] = []
  const existing: LlmConfig = { providers: [{ id: "openai", name: "OpenAI", api_key: "k", models: [] }], default_model: "", embed_model: "" }
  const deps: SetupDeps = {
    getConfig: vi.fn(async () => { calls.push("GET /llm"); return existing }),
    updateConfig: vi.fn(async (c: LlmConfig) => { calls.push(`PUT /llm ${c.providers.map((p) => p.id).join(",")}`); return c }),
    recommended: vi.fn(async (id: string) => { calls.push(`GET recommended ${id}`); return { provider_id: id, model: "m1", candidates: ["m1", "m2"] } }),
    setDefault: vi.fn(async (p: string, m: string) => { calls.push(`PUT default/${p} ${m}`) }),
    test: vi.fn(async (m: string) => { calls.push(`POST test ${m}`); return { ok: true, response: " Hallo! " } }),
    ...over,
  }
  return { deps, calls }
}

describe("setupFlow – Reihenfolge der Aufrufe", () => {
  it("speichert den Anbieter erst nach GET /llm und hängt ihn an (nie nur der neue Anbieter)", async () => {
    const { deps, calls } = fakeDeps()
    await saveProvider(deps, { id: "anthropic", name: "Anthropic", api_key: "sk", models: [] })
    expect(calls).toEqual(["GET /llm", "PUT /llm openai,anthropic"])
  })
  it("ganzer Ablauf: Anbieter → Empfehlung → Standardmodell chat → Test", async () => {
    const { deps, calls } = fakeDeps()
    await saveProvider(deps, { id: "anthropic", name: "Anthropic", api_key: "sk", models: [] })
    const rec = await loadRecommendation(deps, "anthropic")
    await applyModel(deps, rec.model!)
    const out = await runTest(deps, rec.model!, "fallback")
    expect(calls).toEqual(["GET /llm", "PUT /llm openai,anthropic", "GET recommended anthropic", "PUT default/chat m1", "POST test m1"])
    expect(out).toEqual({ ok: true, response: "Hallo!" })
  })
  it("Testfehler wird zur lesbaren Meldung, der Ablauf wirft nicht", async () => {
    const { deps } = fakeDeps({ test: vi.fn(async () => { throw new Error("LLM-Test fehlgeschlagen: invalid x-api-key") }) })
    expect(await runTest(deps, "m1", "fallback")).toEqual({ ok: false, message: "LLM-Test fehlgeschlagen: invalid x-api-key" })
  })
  it("Testfehler ohne Text → Ersatzmeldung", async () => {
    const { deps } = fakeDeps({ test: vi.fn(async () => { throw "kaputt" }) })
    expect(await runTest(deps, "m1", "Keine Antwort vom Modell.")).toEqual({ ok: false, message: "Keine Antwort vom Modell." })
  })
})
