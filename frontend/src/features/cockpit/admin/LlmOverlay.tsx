import { useEffect, useState } from "react"
import { useSearchParams } from "react-router-dom"
import { CheckCircle, Loader2, Plus, XCircle, Zap } from "lucide-react"
import { useTranslation } from "react-i18next"
import { llmApi, type LlmConfig, type LlmProvider } from "@/features/llm/api"
import { ProviderCard } from "@/features/llm/ProviderCard"
import { ProviderForm } from "@/features/llm/ProviderForm"
import { AnthropicUsageCard } from "@/features/llm/AnthropicUsageCard"
import { DefaultModelsSection } from "@/features/llm/DefaultModelsSection"
import { MediaBackendsSection } from "@/features/llm/MediaBackendsSection"
import { TemplatesTab } from "@/features/llm/templates/TemplatesTab"
import { CatalogTab } from "@/features/llm/CatalogTab"
import { configLoaded } from "@/features/llm/defaultModelSave"
import { CockpitButton } from "../CockpitButton"
import { AdminOverlay } from "./AdminOverlay"
import { LLM_TABS, parseLlmTab, templateFromParams, type LlmTab } from "./llmTabs"
import { ADMIN_OVERLAY_THEME } from "@/shared/brand/boxThemes"

export function LlmOverlay({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation("llm")
  const { t: tCommon } = useTranslation("common")
  // null = noch nicht geladen: dann wird nichts angezeigt, was speichern könnte (sonst überschrieb ein leerer
  // Platzhalter alle Anbieter – gefunden 20.10.2026; Schutz aus der früheren Seite /llm übernommen).
  const [loaded, setConfig] = useState<LlmConfig | null>(null)
  const [loadError, setLoadError] = useState(false)
  const config: LlmConfig = loaded ?? { providers: [], default_model: "", embed_model: "", media_models: {} }
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState<{ ok: boolean; msg: string } | null>(null)
  const [showAdd, setShowAdd] = useState(false)
  const [editingIdx, setEditingIdx] = useState<number | null>(null)
  const [searchParams, setSearchParams] = useSearchParams()
  const tab = parseLlmTab(searchParams.get("tab"))
  function setTab(next: LlmTab) {
    const params = new URLSearchParams(searchParams)
    params.set("tab", next)
    params.delete("template")
    setSearchParams(params, { replace: true })
  }

  useEffect(() => { llmApi.getConfig().then(setConfig).catch(() => setLoadError(true)) }, [])

  async function reloadConfig() {
    try { setConfig(await llmApi.getConfig()) } catch (e) { console.error("LLM-Config-Reload fehlgeschlagen:", e) }
  }
  async function save(next: LlmConfig) {
    setSaving(true)
    try { setConfig(await llmApi.updateConfig(next)) } finally { setSaving(false) }
  }
  async function testConnection() {
    setTesting(true); setTestResult(null)
    try {
      const r = await llmApi.testConnection(config.default_model || undefined)
      setTestResult({ ok: true, msg: r.response })
    } catch (e) {
      setTestResult({ ok: false, msg: e instanceof Error ? e.message : tCommon("status.error") })
    } finally { setTesting(false) }
  }
  function addProvider(p: LlmProvider) { const next = { ...config, providers: [...config.providers, p] }; setConfig(next); save(next); setShowAdd(false) }
  function updateProvider(idx: number, p: LlmProvider) { const next = { ...config, providers: config.providers.map((cur, i) => i === idx ? p : cur) }; setConfig(next); save(next); setEditingIdx(null) }
  function deleteProvider(idx: number) {
    const next = { ...config, providers: config.providers.filter((_, i) => i !== idx) }
    setConfig(next); save(next)
    if (editingIdx === idx) setEditingIdx(null)
  }

  return (
    <AdminOverlay theme={ADMIN_OVERLAY_THEME["llm"]}
      eyebrow="Admin"
      title={t("title")}
      onClose={onClose}
      maxWidthClass={tab === "providers" ? "max-w-3xl" : "max-w-6xl"}
    >
      <div className="space-y-6">
        <div role="tablist" className="flex gap-1 border-b border-white/[8%]">
          {LLM_TABS.map((k) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
              className={`-mb-px border-b-2 px-3 py-2 text-sm transition-colors ${
                tab === k ? "border-[#e8eef8] text-[#e8eef8]" : "border-transparent text-[#9aa7bc] hover:text-[#e8eef8]"}`}>
              {t(`tabs.${k}`)}
            </button>
          ))}
        </div>
        {tab === "templates" ? <TemplatesTab initial={templateFromParams(searchParams)} />
          : tab === "catalog" ? <CatalogTab />
          : !configLoaded(loaded) ? (
            <div className="py-10 text-center text-sm text-[#9aa7bc]" data-llm-loading>
              {loadError ? tCommon("status.error") : <><Loader2 size={14} className="inline animate-spin" /> {tCommon("status.loading")}</>}
            </div>
          ) : <>
        <p className="text-sm text-[#9aa7bc]">{t("subtitle")}</p>

        <AnthropicUsageCard />

        <div className="space-y-2">
          <div className="mb-3 flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-widest text-[#9aa7bc]">{t("providers.title")}</p>
            <button onClick={() => setShowAdd(!showAdd)}
              className="flex items-center gap-1.5 rounded-[4px] px-3 py-1.5 text-xs text-[#9aa7bc] transition-colors hover:bg-white/5 hover:text-[#e8eef8]">
              <Plus size={13} /> {tCommon("actions.add")}
            </button>
          </div>
          {config.providers.length === 0 && !showAdd && (
            <p className="py-4 text-center text-sm text-[#9aa7bc]">{t("providers.none")}</p>
          )}
          {config.providers.map((p, i) => (
            editingIdx === i
              ? <ProviderForm key={i} existing={p}
                  onSave={(updated) => updateProvider(i, updated)}
                  onCancel={() => setEditingIdx(null)}
                  onOAuthConnected={async () => { setConfig(await llmApi.getConfig()); setEditingIdx(null) }} />
              : <ProviderCard key={i} provider={p}
                  onEdit={() => setEditingIdx(i)}
                  onDelete={() => deleteProvider(i)}
                  onRevokeOAuth={async () => {
                    if (!confirm(t("providers.revoke_oauth_confirm", { provider: p.name || p.id }))) return
                    await llmApi.oauthRevoke(p.id)
                    setConfig(await llmApi.getConfig())
                  }} />
          ))}
          {showAdd && <ProviderForm onSave={addProvider} onCancel={() => setShowAdd(false)}
            onOAuthConnected={async () => { setConfig(await llmApi.getConfig()); setShowAdd(false) }} />}
        </div>

        <DefaultModelsSection config={config} onSaved={reloadConfig} />

        <MediaBackendsSection />

        <div className="flex items-center gap-3">
          <CockpitButton tone="primary" onClick={testConnection} disabled={testing || !config.default_model}>
            {testing ? <Loader2 size={14} className="mr-1 inline animate-spin" /> : <Zap size={14} className="mr-1 inline" />}
            {t("test.button")}
          </CockpitButton>
          {saving && <span className="text-xs text-[#9aa7bc]">{t("test.saving")}</span>}
          {testResult && (
            <span className={`flex items-center gap-1.5 text-sm ${testResult.ok ? "text-emerald-400" : "text-rose-400"}`}>
              {testResult.ok ? <CheckCircle size={15} /> : <XCircle size={15} />}
              {testResult.ok ? t("test.ok", { response: testResult.msg }) : testResult.msg}
            </span>
          )}
        </div>
        </>}
      </div>
    </AdminOverlay>
  )
}
