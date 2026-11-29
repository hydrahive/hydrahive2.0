import type { MyAccess } from "@/features/access/types"

/**
 * Zugriff und alte Adressen je Bereichsfenster – ohne Lader (Review-Welle 2).
 * Eigene Datei, damit Menüs (nav-config, Startseite) die Freigaben prüfen können,
 * ohne das Register mit seinen dynamischen Importen in den Start zu ziehen.
 * Das Register (registry.ts) ergänzt hier nur die Lader.
 */
export type OverlayId =
  | "users" | "modules" | "plugins" | "credentials" | "mcp" | "llm" | "extensions"
  | "system" | "system-settings" | "containers" | "vms" | "nodes" | "jobs"
  | "scheduled-tasks" | "access" | "archive" | "federation" | "zahnfee" | "agent-rights" | "research-apis"
  | "setup"

export type OverlayAccess = "admin" | "everyone" | { capability: string }

export interface OverlayAccessDef {
  access: OverlayAccess
  /** Alte Seiten-Adressen, die dieses Fenster öffnen (OverlayEntry bzw. Admin-Kacheln, Menüs). */
  legacyPaths: string[]
}

export const OVERLAY_ACCESS: Record<OverlayId, OverlayAccessDef> = {
  users: { access: "admin", legacyPaths: ["/users"] },
  modules: { access: "admin", legacyPaths: ["/modules"] },
  plugins: { access: "admin", legacyPaths: ["/plugins"] },
  credentials: { access: "everyone", legacyPaths: ["/credentials"] },
  mcp: { access: "everyone", legacyPaths: ["/mcp"] },
  llm: { access: "admin", legacyPaths: ["/llm"] },
  extensions: { access: "admin", legacyPaths: ["/extensions"] },
  system: { access: "everyone", legacyPaths: ["/system"] },
  "system-settings": { access: "admin", legacyPaths: ["/system/settings"] },
  containers: { access: { capability: "core.containers" }, legacyPaths: ["/containers"] },
  vms: { access: { capability: "core.vms" }, legacyPaths: ["/vms"] },
  nodes: { access: "admin", legacyPaths: ["/nodes"] },
  jobs: { access: "admin", legacyPaths: ["/jobs"] },
  "scheduled-tasks": { access: "admin", legacyPaths: ["/scheduled-tasks"] },
  access: { access: "admin", legacyPaths: ["/access"] },
  archive: { access: "admin", legacyPaths: ["/archive"] },
  federation: { access: { capability: "core.federation" }, legacyPaths: ["/federation"] },
  zahnfee: { access: "admin", legacyPaths: ["/zahnfee", "/zahnfee-config"] },
  "agent-rights": { access: "admin", legacyPaths: ["/agent-rights"] },
  // Review-Welle 3, W3c (R9): Backend /api/research-apis ist require_admin.
  "research-apis": { access: "admin", legacyPaths: ["/research-apis"] },
  // Erststart-Assistent (docs/specs/erststart-assistent.md, E6): Einrichtung schreibt /api/llm (require_admin).
  setup: { access: "admin", legacyPaths: [] },
}

/**
 * Darf `access` dieses Fenster öffnen?
 * Admin → alles. "everyone" → jeder Eingeloggte. {capability} → nur mit dieser Freigabe.
 * Ohne geladene Freigaben (null) → nein; Host und Menüs entscheiden dann über die Rolle.
 */
export function overlayAllowed(def: Pick<OverlayAccessDef, "access">, access: MyAccess | null): boolean {
  if (!access) return false
  if (access.admin) return true
  if (def.access === "everyone") return true
  if (def.access === "admin") return false
  return Boolean(access.capabilities[def.access.capability])
}

const OVERLAY_BY_PATH: Record<string, OverlayId> = Object.fromEntries(
  (Object.keys(OVERLAY_ACCESS) as OverlayId[]).flatMap((id) => OVERLAY_ACCESS[id].legacyPaths.map((p) => [p, id] as const)),
)

/** Fenster zu einer alten Adresse, sonst null. */
export function overlayIdForPath(path: string): OverlayId | null {
  return Object.hasOwn(OVERLAY_BY_PATH, path) ? OVERLAY_BY_PATH[path] : null
}

/**
 * Darf der Eintrag eines Menüs (Pfad eines Fensters) gezeigt werden?
 * null, wenn der Pfad zu keinem Fenster gehört. Solange die Freigaben noch laden, entscheidet die
 * Rolle: Admins sehen alles, Nutzer nur Fenster für alle (keine Freigabe-Fenster aufblitzen lassen).
 */
export function overlayPathVisible(path: string, role: string | null, access: MyAccess | null): boolean | null {
  const id = overlayIdForPath(path)
  if (!id) return null
  const def = OVERLAY_ACCESS[id]
  if (access) return overlayAllowed(def, access)
  if (role === "admin") return true
  return def.access === "everyone"
}
