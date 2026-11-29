// Zustand des Assistenten als Reducer (Schrittfolge ohne DOM testbar, Etappe E2 / E8).
import { nextStep, preselectedModel, prevStep, type Recommendation, type SetupStep } from "./setupLogic"

export type TestState =
  | { status: "idle" }
  | { status: "running" }
  | { status: "ok"; response: string }
  | { status: "failed"; message: string }

export interface WizardState {
  step: SetupStep
  providerId: string
  /** Gewähltes Standardmodell (vorausgewählt aus der Empfehlung, änderbar). */
  model: string
  recommendation: Recommendation | null
  test: TestState
  busy: boolean
  error: string | null
}

export type WizardAction =
  | { type: "pick_provider"; providerId: string }
  | { type: "busy" }
  | { type: "failed"; message: string }
  | { type: "provider_saved" }
  | { type: "recommendation"; recommendation: Recommendation }
  | { type: "set_model"; model: string }
  | { type: "model_applied" }
  | { type: "test_running" }
  | { type: "test_done"; outcome: { ok: true; response: string } | { ok: false; message: string } }
  | { type: "back" }

export const INITIAL_WIZARD: WizardState = {
  step: "provider", providerId: "", model: "", recommendation: null, test: { status: "idle" }, busy: false, error: null,
}

export function wizardReducer(state: WizardState, action: WizardAction): WizardState {
  switch (action.type) {
    case "pick_provider":
      // Anderer Anbieter → alte Empfehlung und Modell verwerfen.
      return state.providerId === action.providerId
        ? { ...state, step: "access", error: null }
        : { ...state, step: "access", providerId: action.providerId, model: "", recommendation: null, test: { status: "idle" }, error: null }
    case "busy":
      return { ...state, busy: true, error: null }
    case "failed":
      return { ...state, busy: false, error: action.message }
    case "provider_saved":
      return { ...state, step: nextStep("access"), busy: false, error: null }
    case "recommendation":
      // Vorauswahl = Karte „Empfohlen“ (tiers.recommended, laut API gleich model); eine eigene Wahl bleibt.
      return { ...state, recommendation: action.recommendation, model: state.model || preselectedModel(action.recommendation), busy: false }
    case "set_model":
      return { ...state, model: action.model }
    case "model_applied":
      return { ...state, step: nextStep("model"), busy: false, error: null, test: { status: "idle" } }
    case "test_running":
      return { ...state, test: { status: "running" }, error: null }
    case "test_done":
      return { ...state, test: action.outcome.ok ? { status: "ok", response: action.outcome.response } : { status: "failed", message: action.outcome.message } }
    case "back":
      return { ...state, step: prevStep(state.step), busy: false, error: null, test: { status: "idle" } }
  }
}

/** Darf „Weiter“ im Modell-Schritt gedrückt werden? */
export function canApplyModel(state: WizardState): boolean {
  return !state.busy && state.model.trim().length > 0
}
