// Ansicht des Assistenten „Erste Einrichtung“ ohne eigenen Zustand (statisch testbar). Zustand: SetupOverlay.tsx.
import { Loader2 } from "lucide-react"
import { useTranslation } from "react-i18next"
import { CockpitButton } from "@/features/cockpit/CockpitButton"
import type { LlmConfig, LlmProvider } from "@/features/llm/api"
import { ProviderForm } from "@/features/llm/ProviderForm"
import { providerDraft, providerLabel } from "./setupLogic"
import { ModelStep, ProviderStep, StepIndicator, TestStep } from "./SetupSteps"
import { SETUP_NS } from "./setupTexts"
import { canApplyModel, type WizardState } from "./setupWizard"

export interface WizardHandlers {
  onPick: (providerId: string) => void
  onSaveProvider: (provider: LlmProvider) => void
  onOAuthConnected: () => void
  onModel: (model: string) => void
  onApplyModel: () => void
  onRetryTest: () => void
  onBack: () => void
  onFinish: () => void
  onSkip: () => void
}

/** Inhalt des aktuellen Schritts. */
export function SetupWizardBody({ state, config, h }: { state: WizardState; config: LlmConfig | null; h: WizardHandlers }) {
  const { t } = useTranslation(SETUP_NS)
  const configured = config?.providers.map((p) => p.id) ?? []
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <StepIndicator step={state.step} />
      {state.step === "provider" && <ProviderStep selected={state.providerId} configured={configured} onPick={h.onPick} />}
      {state.step === "provider" && <p className="text-[11px] text-[#5f6d84]" data-setup-skip-hint="1">{t("skip_hint")}</p>}
      {state.step === "access" && (
        <div className="space-y-3" data-setup-step="access">
          <p className="text-sm text-[#9aa7bc]">{t("access.intro")}</p>
          {/* Vorhandenes Formular samt OAuth-Login (ProviderForm/OAuthFlow), Anbieter fest vorgewählt. */}
          <ProviderForm key={state.providerId} existing={providerDraft(config, state.providerId, providerLabel(state.providerId))}
            onSave={h.onSaveProvider} onOAuthConnected={h.onOAuthConnected} />
          {state.busy && <p className="flex items-center gap-2 text-xs text-[#9aa7bc]"><Loader2 size={12} className="animate-spin" />{t("access.saving")}</p>}
        </div>
      )}
      {state.step === "model" && (
        <ModelStep providerName={providerLabel(state.providerId)} recommendation={state.recommendation} model={state.model}
          loading={state.busy && !state.recommendation} onChange={h.onModel} />
      )}
      {state.step === "test" && <TestStep model={state.model} test={state.test} />}
      {state.error && <p role="alert" data-setup-error="1" className="rounded-[4px] border border-rose-400/30 bg-rose-500/10 p-2 text-sm text-rose-200">{state.error}</p>}
    </div>
  )
}

/** Fußleiste: Zurück, Weiter bzw. Erneut testen / Fertig. */
export function SetupWizardFooter({ state, h }: { state: WizardState; h: WizardHandlers }) {
  const { t } = useTranslation(SETUP_NS)
  return (
    <>
      {/* Überspringen (E7) geht in jedem Schritt, außer nach erfolgreichem Test – dann ist „Fertig“ dran. */}
      {state.test.status !== "ok" && (
        <CockpitButton type="button" onClick={h.onSkip} disabled={state.busy} title={t("skip_hint")} data-setup-action="skip">{t("actions.skip")}</CockpitButton>
      )}
      {state.step !== "provider" && (
        <CockpitButton type="button" onClick={h.onBack} disabled={state.busy || state.test.status === "running"} data-setup-action="back">{t("actions.back")}</CockpitButton>
      )}
      <div className="flex-1" />
      {state.step === "model" && (
        <CockpitButton type="button" tone="primary" onClick={h.onApplyModel} disabled={!canApplyModel(state)} data-setup-action="apply-model">
          {state.busy && state.recommendation ? <Loader2 size={12} className="mr-1 inline animate-spin" /> : null}{t("actions.next")}
        </CockpitButton>
      )}
      {state.step === "test" && state.test.status === "failed" && (
        <CockpitButton type="button" onClick={h.onRetryTest} data-setup-action="retry">{t("test.retry")}</CockpitButton>
      )}
      {state.step === "test" && (
        <CockpitButton type="button" tone="primary" onClick={h.onFinish} disabled={state.test.status !== "ok"} data-setup-action="finish">{t("actions.finish")}</CockpitButton>
      )}
    </>
  )
}
