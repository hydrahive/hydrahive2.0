import type { BrowserKey, PairingCode } from "./api"

/** Zustand des Profil-Abschnitts „Browser koppeln“ als reine Funktionen, damit der Ablauf ohne DOM testbar ist. */
export interface PairingState {
  keys: BrowserKey[]
  load: "loading" | "ok" | "error"
  code: PairingCode | null
  /** key_ids, die beim Erzeugen des Codes schon gekoppelt waren (neuer Eintrag = Kopplung gelungen). */
  baseline: string[]
  removeTarget: BrowserKey | null
}

export type PairingAction =
  | { type: "loaded"; keys: BrowserKey[] }
  | { type: "loadFailed" }
  | { type: "reload" }
  | { type: "codeCreated"; code: PairingCode }
  | { type: "codeDismissed" }
  | { type: "tick"; now: number }
  | { type: "askRemove"; key: BrowserKey }
  | { type: "cancelRemove" }

export const initialPairingState: PairingState = { keys: [], load: "loading", code: null, baseline: [], removeTarget: null }

export function pairingReducer(state: PairingState, action: PairingAction): PairingState {
  switch (action.type) {
    case "loaded": {
      // Taucht ein Browser auf, der beim Erzeugen noch nicht da war, ist die Kopplung gelungen: Code ausblenden.
      const paired = state.code !== null && action.keys.some((key) => !state.baseline.includes(key.key_id))
      return { ...state, keys: action.keys, load: "ok", code: paired ? null : state.code, baseline: paired ? [] : state.baseline }
    }
    case "loadFailed":
      return { ...state, load: "error" }
    case "reload":
      return { ...state, load: "loading" }
    case "codeCreated":
      return { ...state, code: action.code, baseline: state.keys.map((key) => key.key_id) }
    case "codeDismissed":
      return { ...state, code: null, baseline: [] }
    case "tick":
      // Abgelaufener Code bleibt nicht stehen.
      return state.code && Date.parse(state.code.expires_at) <= action.now ? { ...state, code: null, baseline: [] } : state
    case "askRemove":
      return { ...state, removeTarget: action.key }
    case "cancelRemove":
      return { ...state, removeTarget: null }
  }
}
