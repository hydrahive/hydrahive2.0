import { create } from "zustand"
import { setupApi } from "./setupApi"
import type { SetupStatus } from "./setupLogic"

interface SetupStore {
  /** null = noch nicht geladen (dann weder Hinweis noch Assistent). */
  status: SetupStatus | null
  /** In dieser Sitzung schon einmal von selbst geöffnet. */
  autoOpened: boolean
  load: () => Promise<void>
  setStatus: (status: SetupStatus) => void
  markAutoOpened: () => void
}

/** Status der ersten Einrichtung, geteilt von Startseite und Assistent (Status neu laden nach Abschluss). */
export const useSetupStore = create<SetupStore>((set) => ({
  status: null,
  autoOpened: false,
  load: async () => {
    try {
      set({ status: await setupApi.status() })
    } catch {
      // Der Status ist nur ein Wegweiser: Ohne Antwort zeigt die Startseite einfach keinen Hinweis.
    }
  },
  setStatus: (status) => set({ status }),
  markAutoOpened: () => set({ autoOpened: true }),
}))
