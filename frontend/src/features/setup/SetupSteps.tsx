// Darstellung der einzelnen Schritte (ohne Zustand, statisch testbar). Zustand: SetupOverlay.tsx.
import { CheckCircle, Loader2, XCircle } from "lucide-react"
import { useTranslation } from "react-i18next"
import { KNOWN_PROVIDERS } from "@/features/llm/_llm_providers"
import { SETUP_STEPS, stepIndex, type Recommendation, type SetupStep } from "./setupLogic"
import { SETUP_NS } from "./setupTexts"
import type { TestState } from "./setupWizard"

export function StepIndicator({ step }: { step: SetupStep }) {
  const { t } = useTranslation(SETUP_NS)
  const current = stepIndex(step)
  return (
    <div data-setup-steps="1">
      <p className="text-[11px] text-[#9aa7bc]">{t("step_of", { n: current + 1, total: SETUP_STEPS.length })}</p>
      <ol className="mt-1 flex flex-wrap gap-1.5">
        {SETUP_STEPS.map((s, i) => (
          <li key={s} data-step={s} aria-current={i === current ? "step" : undefined}
            className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${i === current ? "border-[#69d7ff]/60 bg-[#163248] text-[#c8f2ff]" : i < current ? "border-emerald-400/30 text-emerald-300" : "border-s-rand text-[#5f6d84]"}`}>
            {i + 1}. {t(`steps.${s}`)}
          </li>
        ))}
      </ol>
    </div>
  )
}

export function ProviderStep({ selected, configured, onPick }: { selected: string; configured: string[]; onPick: (id: string) => void }) {
  const { t } = useTranslation(SETUP_NS)
  return (
    <div className="space-y-3" data-setup-step="provider">
      <p className="text-sm text-[#9aa7bc]">{t("provider.intro")}</p>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {KNOWN_PROVIDERS.map((p) => (
          <button key={p.id} type="button" onClick={() => onPick(p.id)} data-provider={p.id} aria-pressed={selected === p.id}
            className={`flex items-center justify-between gap-2 rounded-[4px] border px-3 py-2 text-left text-sm ${selected === p.id ? "border-[#69d7ff]/60 bg-[#163248] text-[#c8f2ff]" : "border-s-rand bg-s-innen text-[#e8eef8] hover:border-s-rand-hover"}`}>
            <span className="font-bold">{p.name}</span>
            {configured.includes(p.id) && <span className="text-[11px] text-emerald-300">{t("provider.configured")}</span>}
          </button>
        ))}
      </div>
    </div>
  )
}

export function ModelStep({ providerName, recommendation, model, loading, onChange }: {
  providerName: string; recommendation: Recommendation | null; model: string; loading: boolean; onChange: (m: string) => void
}) {
  const { t } = useTranslation(SETUP_NS)
  if (loading || !recommendation) {
    return <p className="flex items-center gap-2 text-sm text-[#9aa7bc]" data-setup-step="model"><Loader2 size={14} className="animate-spin" />{t("model.loading")}</p>
  }
  const options = recommendation.candidates.includes(model) || !model ? recommendation.candidates : [model, ...recommendation.candidates]
  return (
    <div className="space-y-3" data-setup-step="model">
      {recommendation.model
        ? <p className="text-sm text-[#9aa7bc]">{t("model.intro", { provider: providerName })}</p>
        : <p className="text-sm text-amber-200" data-setup-no-model="1">{t("model.none")}</p>}
      <label className="block text-xs text-[#9aa7bc]">
        {t("model.label")}
        {options.length > 0 ? (
          <select value={model} onChange={(e) => onChange(e.target.value)} data-setup-model-select="1"
            className="mt-1 w-full rounded-[4px] border border-s-rand bg-s-tief px-3 py-2 text-sm text-[#e8eef8] focus:outline-none">
            {options.map((m) => (
              <option key={m} value={m}>{m}{m === recommendation.model ? ` (${t("model.recommended")})` : ""}</option>
            ))}
          </select>
        ) : (
          <input value={model} onChange={(e) => onChange(e.target.value)} placeholder={t("model.manual_placeholder")} data-setup-model-input="1"
            className="mt-1 w-full rounded-[4px] border border-s-rand bg-s-tief px-3 py-2 font-mono text-sm text-[#e8eef8] placeholder:text-[#5f6d84] focus:outline-none" />
        )}
      </label>
    </div>
  )
}

export function TestStep({ model, test }: { model: string; test: TestState }) {
  const { t } = useTranslation(SETUP_NS)
  return (
    <div className="space-y-3" data-setup-step="test">
      <p className="text-sm text-[#9aa7bc]">{t("test.intro", { model })}</p>
      {test.status === "running" && (
        <p className="flex items-center gap-2 text-sm text-[#9aa7bc]" data-setup-test="running"><Loader2 size={14} className="animate-spin" />{t("test.running")}</p>
      )}
      {test.status === "ok" && (
        <div className="rounded-[4px] border border-emerald-400/30 bg-emerald-500/10 p-3" data-setup-test="ok">
          <p className="flex items-center gap-1.5 text-sm font-bold text-emerald-300"><CheckCircle size={15} />{t("test.ok")}</p>
          <p className="mt-2 whitespace-pre-wrap text-sm text-[#e8eef8]">{test.response || t("test.empty")}</p>
          <p className="mt-2 text-xs text-[#9aa7bc]">{t("test.done_hint")}</p>
        </div>
      )}
      {test.status === "failed" && (
        <div role="alert" className="rounded-[4px] border border-rose-400/30 bg-rose-500/10 p-3" data-setup-test="failed">
          <p className="flex items-center gap-1.5 text-sm font-bold text-rose-300"><XCircle size={15} />{t("test.failed")}</p>
          <p className="mt-2 text-sm text-[#e8eef8]">{test.message}</p>
          <p className="mt-2 text-xs text-[#9aa7bc]">{t("test.failed_hint")}</p>
        </div>
      )}
    </div>
  )
}
