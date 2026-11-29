import type { ComponentType } from "react"
import type { MyAccess } from "@/features/access/types"

/**
 * Gemeinsames Fenster-Register (Review-Welle 2, Etappe W2a).
 *
 * Jedes Bereichsfenster gibt es genau einmal. Es öffnet sich per `?section=<id>`
 * auf jeder Seite und in jedem Cockpit (OverlayHost im Layout). Ob es öffnet,
 * entscheidet die Freigabe (`access`), nicht die Rolle. Das Backend bleibt die
 * Wahrheit, das Frontend blendet nur aus.
 *
 * Fenster werden per `load()` lazy geladen, damit das Start-Bundle klein bleibt.
 */
export type OverlayId =
  | "users" | "modules" | "plugins" | "credentials" | "mcp" | "llm" | "extensions"
  | "system" | "system-settings" | "containers" | "vms" | "nodes" | "jobs"
  | "scheduled-tasks" | "access" | "archive" | "federation" | "zahnfee" | "agent-rights"

export type OverlayComponent = ComponentType<{ onClose: () => void }>
export type OverlayAccess = "admin" | "everyone" | { capability: string }

export interface OverlayDef {
  load: () => Promise<{ default: OverlayComponent }>
  access: OverlayAccess
  /** Alte Seiten-Adressen, die dieses Fenster öffnen (OverlayEntry bzw. Admin-Kacheln). */
  legacyPaths: string[]
}

const named = <M, K extends keyof M>(p: Promise<M>, key: K) =>
  p.then((m) => ({ default: m[key] as unknown as OverlayComponent }))

export const OVERLAYS: Record<OverlayId, OverlayDef> = {
  users: { access: "admin", legacyPaths: ["/users"],
    load: () => named(import("@/features/cockpit/admin/UsersOverlay"), "UsersOverlay") },
  modules: { access: "admin", legacyPaths: ["/modules"],
    load: () => named(import("@/features/cockpit/admin/ModulesOverlay"), "ModulesOverlay") },
  plugins: { access: "admin", legacyPaths: ["/plugins"],
    load: () => named(import("@/features/cockpit/admin/PluginsOverlay"), "PluginsOverlay") },
  // Eigene Zugangsdaten für alle; Admin-Teile blendet das Fenster selbst per Rolle ein.
  credentials: { access: "everyone", legacyPaths: ["/credentials"],
    load: () => named(import("@/features/cockpit/admin/CredentialsOverlay"), "CredentialsOverlay") },
  // Lesen für alle (Backend require_auth), schreiben nur Admin; Lesemodus folgt in W2b.
  mcp: { access: "everyone", legacyPaths: ["/mcp"],
    load: () => named(import("@/features/cockpit/admin/McpOverlay"), "McpOverlay") },
  llm: { access: "admin", legacyPaths: ["/llm"],
    load: () => named(import("@/features/cockpit/admin/LlmOverlay"), "LlmOverlay") },
  extensions: { access: "admin", legacyPaths: ["/extensions"],
    load: () => named(import("@/features/cockpit/admin/ExtensionsOverlay"), "ExtensionsOverlay") },
  // Nicht-Admins lesen den System-Zustand (wie bisher auf /system).
  system: { access: "everyone", legacyPaths: ["/system"],
    load: () => named(import("@/features/cockpit/admin/SystemOverlay"), "SystemOverlay") },
  "system-settings": { access: "admin", legacyPaths: ["/system/settings"],
    load: () => named(import("@/features/cockpit/admin/SystemSettingsOverlay"), "SystemSettingsOverlay") },
  containers: { access: { capability: "core.containers" }, legacyPaths: ["/containers"],
    load: () => named(import("./ContainersSection"), "ContainersSection") },
  vms: { access: { capability: "core.vms" }, legacyPaths: ["/vms"],
    load: () => named(import("@/features/cockpit/admin/VMsOverlay"), "VMsOverlay") },
  nodes: { access: "admin", legacyPaths: ["/nodes"],
    load: () => named(import("@/features/cockpit/admin/NodesOverlay"), "NodesOverlay") },
  jobs: { access: "admin", legacyPaths: ["/jobs"],
    load: () => named(import("@/features/cockpit/admin/JobsOverlay"), "JobsOverlay") },
  "scheduled-tasks": { access: "admin", legacyPaths: ["/scheduled-tasks"],
    load: () => named(import("@/features/cockpit/admin/ScheduledTasksOverlay"), "ScheduledTasksOverlay") },
  access: { access: "admin", legacyPaths: ["/access"],
    load: () => named(import("@/features/access/GrantsOverlay"), "GrantsOverlay") },
  archive: { access: "admin", legacyPaths: ["/archive"],
    load: () => named(import("@/features/archive/ArchiveOverlay"), "ArchiveOverlay") },
  federation: { access: { capability: "core.federation" }, legacyPaths: ["/federation"],
    load: () => named(import("@/features/cockpit/admin/FederationOverlay"), "FederationOverlay") },
  // /zahnfee = Auswertung (frühere Seite), /zahnfee-config = Admin-Kachel (öffnet tab=einstellungen).
  zahnfee: { access: "admin", legacyPaths: ["/zahnfee", "/zahnfee-config"],
    load: () => named(import("@/features/cockpit/admin/ZahnfeeOverlay"), "ZahnfeeOverlay") },
  "agent-rights": { access: "admin", legacyPaths: ["/agent-rights"],
    load: () => named(import("@/features/cockpit/admin/AgentRightsOverlay"), "AgentRightsOverlay") },
}

export const OVERLAY_IDS = Object.keys(OVERLAYS) as OverlayId[]

export function isOverlayId(value: string | null | undefined): value is OverlayId {
  return typeof value === "string" && Object.prototype.hasOwnProperty.call(OVERLAYS, value)
}

/**
 * Darf `access` dieses Fenster öffnen?
 * Admin → alles. "everyone" → jeder Eingeloggte. {capability} → nur mit dieser Freigabe.
 * Ohne geladene Freigaben (null) → nein; der Host entscheidet dann über die Rolle (siehe OverlayHost).
 */
export function overlayAllowed(def: OverlayDef, access: MyAccess | null): boolean {
  if (!access) return false
  if (access.admin) return true
  if (def.access === "everyone") return true
  if (def.access === "admin") return false
  return Boolean(access.capabilities[def.access.capability])
}

/** Aktions-Kennungen der Admin-Kacheln, die nicht über ihren Pfad auflösbar sind. */
const OVERLAY_BY_ACTION: Record<string, OverlayId> = {
  users: "users", modules: "modules", plugins: "plugins", credentials: "credentials",
  extensions: "extensions", system: "system", archive: "archive",
}

const OVERLAY_BY_PATH: Record<string, OverlayId> = Object.fromEntries(
  OVERLAY_IDS.flatMap((id) => OVERLAYS[id].legacyPaths.map((p) => [p, id] as const)),
)

/** Fenster zu einer alten Adresse bzw. Kachel (Aktion vor Pfad), sonst null. */
export function overlayForPath(path: string, actionId?: string): OverlayId | null {
  return (actionId ? OVERLAY_BY_ACTION[actionId] : undefined) ?? OVERLAY_BY_PATH[path] ?? null
}
