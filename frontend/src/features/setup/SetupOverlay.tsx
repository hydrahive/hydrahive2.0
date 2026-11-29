// Fenster „Erste Einrichtung“ (docs/specs/erststart-assistent.md, Etappe E2/E6): `?section=setup`, nur Admins,
// lazy über das Overlay-Register. Ablauf: PUT /api/llm (an bestehende Konfig angehängt) → Empfehlung →
// PUT /api/llm/default/chat → POST /api/llm/test → Status neu laden → Fenster zu.
import { useCallback, useEffect, useReducer, useState } from "react"
import { useTranslation } from "react-i18next"
import { AdminOverlay } from "@/features/cockpit/admin/AdminOverlay"
import type { LlmConfig, LlmProvider } from "@/features/llm/api"
import { ADMIN_OVERLAY_THEME } from "@/shared/brand/boxThemes"
import { setupApi } from "./setupApi"
import { applyModel, finishSetup, loadRecommendation, runTest, saveProvider, SETUP_DEPS, skipSetup, type SetupDeps } from "./setupFlow"
import { errorMessage } from "./setupLogic"
import { useSetupStore } from "./setupStore"
import { SETUP_NS } from "./setupTexts"
import { INITIAL_WIZARD, wizardReducer } from "./setupWizard"
import { SetupWizardBody, SetupWizardFooter, type WizardHandlers } from "./SetupWizardView"

export function SetupOverlay({ onClose, deps = SETUP_DEPS }: { onClose: () => void; deps?: SetupDeps }) {
  const { t } = useTranslation(SETUP_NS)
  const [state, dispatch] = useReducer(wizardReducer, INITIAL_WIZARD)
  const [config, setConfig] = useState<LlmConfig | null>(null)
  const reloadStatus = useSetupStore((s) => s.load)
  const setStatus = useSetupStore((s) => s.setStatus)

  useEffect(() => { deps.getConfig().then(setConfig).catch(() => {}) }, [deps])

  const fetchRecommendation = useCallback(async (providerId: string) => {
    try {
      dispatch({ type: "recommendation", recommendation: await loadRecommendation(deps, providerId) })
    } catch (e) {
      // Ohne Empfehlung bleibt die freie Eingabe der Modell-ID (ModelStep), dazu die Meldung.
      dispatch({ type: "recommendation", recommendation: { provider_id: providerId, model: null, candidates: [] } })
      dispatch({ type: "failed", message: errorMessage(e, t("errors.generic")) })
    }
  }, [deps, t])

  const startTest = useCallback(async (model: string) => {
    dispatch({ type: "test_running" })
    dispatch({ type: "test_done", outcome: await runTest(deps, model, t("errors.test_generic")) })
  }, [deps, t])

  async function afterProviderSaved(providerId: string) {
    dispatch({ type: "provider_saved" })
    dispatch({ type: "busy" })
    await fetchRecommendation(providerId)
  }

  const h: WizardHandlers = {
    onPick: (providerId) => dispatch({ type: "pick_provider", providerId }),
    onSaveProvider: async (provider: LlmProvider) => {
      dispatch({ type: "busy" })
      try {
        setConfig(await saveProvider(deps, provider))
      } catch (e) {
        dispatch({ type: "failed", message: errorMessage(e, t("errors.generic")) })
        return
      }
      await afterProviderSaved(provider.id)
    },
    // Der OAuth-Tausch schreibt den Anbieter serverseitig in die llm.json – nur neu laden.
    onOAuthConnected: async () => {
      dispatch({ type: "busy" })
      try { setConfig(await deps.getConfig()) } catch { /* Anzeige der Liste ist nur Komfort */ }
      await afterProviderSaved(state.providerId)
    },
    onModel: (model) => dispatch({ type: "set_model", model }),
    onApplyModel: async () => {
      const model = state.model.trim()
      dispatch({ type: "busy" })
      try {
        await applyModel(deps, model)
      } catch (e) {
        dispatch({ type: "failed", message: errorMessage(e, t("errors.generic")) })
        return
      }
      dispatch({ type: "model_applied" })
      await startTest(model)
    },
    onRetryTest: () => { void startTest(state.model.trim()) },
    onBack: () => dispatch({ type: "back" }),
    onFinish: () => { void finishSetup(reloadStatus, onClose) },
    onSkip: async () => {
      dispatch({ type: "busy" })
      try {
        await skipSetup(() => setupApi.skip(true), setStatus, onClose)
      } catch (e) {
        dispatch({ type: "failed", message: errorMessage(e, t("errors.generic")) })
      }
    },
  }

  return (
    <AdminOverlay theme={ADMIN_OVERLAY_THEME.setup} eyebrow={t("eyebrow")} title={t("title")} description={t("description")}
      onClose={onClose} maxWidthClass="max-w-3xl" footer={<SetupWizardFooter state={state} h={h} />}>
      <SetupWizardBody state={state} config={config} h={h} />
    </AdminOverlay>
  )
}
