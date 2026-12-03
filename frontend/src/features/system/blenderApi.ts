import { api } from "@/shared/api-client"
import type { LocalMediaBlockReason } from "./localMediaApi"

export interface BlenderStatus {
  installed: boolean
  can_install: boolean
  can_uninstall: boolean
  blocked_reason: LocalMediaBlockReason | null
  gpu: { name: string; vram_mib: number } | null
  min_vram_mib: number
  free_bytes: number
  min_free_bytes: number
  download_bytes: number
  installed_bytes: number
  running: boolean
  /** Inhalt der wartenden Anfrage ("blender-install", "blender-uninstall", …), sonst leer. */
  running_action?: string
}

export const blenderApi = {
  status: () => api.get<BlenderStatus>("/system/blender/status"),
  install: () => api.post<{ started: boolean }>("/system/blender/install", {}),
  uninstall: () => api.post<{ started: boolean }>("/system/blender/uninstall", {}),
  log: (tail = 300) => api.get<{ lines: string[]; exists: boolean }>(`/system/blender/log?tail=${tail}`),
}

/** Ergebnis des LETZTEN Blender-Laufs im gemeinsamen Log (installer/local-media-ctl.sh). */
export function blenderOutcome(lines: string[]): "ok" | "failed" | null {
  for (let i = lines.length - 1; i >= 0; i--) {
    if (lines[i].includes("===== ")) return null
    if (lines[i].includes("[hh2-media] FERTIG: blender-")) return "ok"
    if (lines[i].includes("[hh2-media] FEHLER:")) return "failed"
  }
  return null
}
