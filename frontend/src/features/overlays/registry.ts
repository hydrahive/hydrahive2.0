import type { ComponentType } from "react"
import { OVERLAY_ACCESS, overlayAllowed, type OverlayAccess, type OverlayId } from "./overlayAccess"

export { overlayAllowed, type OverlayAccess, type OverlayId }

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

export type OverlayComponent = ComponentType<{ onClose: () => void }>

export interface OverlayDef {
  load: () => Promise<{ default: OverlayComponent }>
  access: OverlayAccess
  /** Alte Seiten-Adressen, die dieses Fenster öffnen (OverlayEntry bzw. Admin-Kacheln). */
  legacyPaths: string[]
}

const named = <M, K extends keyof M>(p: Promise<M>, key: K) =>
  p.then((m) => ({ default: m[key] as unknown as OverlayComponent }))

export const OVERLAYS: Record<OverlayId, OverlayDef> = {
  users: { ...OVERLAY_ACCESS.users,
    load: () => named(import("@/features/cockpit/admin/UsersOverlay"), "UsersOverlay") },
  modules: { ...OVERLAY_ACCESS.modules,
    load: () => named(import("@/features/cockpit/admin/ModulesOverlay"), "ModulesOverlay") },
  plugins: { ...OVERLAY_ACCESS.plugins,
    load: () => named(import("@/features/cockpit/admin/PluginsOverlay"), "PluginsOverlay") },
  // Eigene Zugangsdaten für alle; Admin-Teile blendet das Fenster selbst per Rolle ein.
  credentials: { ...OVERLAY_ACCESS.credentials,
    load: () => named(import("@/features/cockpit/admin/CredentialsOverlay"), "CredentialsOverlay") },
  // Lesen für alle (Backend require_auth), schreiben nur Admin (Lesemodus im Fenster).
  mcp: { ...OVERLAY_ACCESS.mcp,
    load: () => named(import("@/features/cockpit/admin/McpOverlay"), "McpOverlay") },
  llm: { ...OVERLAY_ACCESS.llm,
    load: () => named(import("@/features/cockpit/admin/LlmOverlay"), "LlmOverlay") },
  extensions: { ...OVERLAY_ACCESS.extensions,
    load: () => named(import("@/features/cockpit/admin/ExtensionsOverlay"), "ExtensionsOverlay") },
  // Nicht-Admins lesen den System-Zustand (wie bisher auf /system).
  system: { ...OVERLAY_ACCESS.system,
    load: () => named(import("@/features/cockpit/admin/SystemOverlay"), "SystemOverlay") },
  "system-settings": { ...OVERLAY_ACCESS["system-settings"],
    load: () => named(import("@/features/cockpit/admin/SystemSettingsOverlay"), "SystemSettingsOverlay") },
  containers: { ...OVERLAY_ACCESS.containers,
    load: () => named(import("./ContainersSection"), "ContainersSection") },
  vms: { ...OVERLAY_ACCESS.vms,
    load: () => named(import("@/features/cockpit/admin/VMsOverlay"), "VMsOverlay") },
  nodes: { ...OVERLAY_ACCESS.nodes,
    load: () => named(import("@/features/cockpit/admin/NodesOverlay"), "NodesOverlay") },
  jobs: { ...OVERLAY_ACCESS.jobs,
    load: () => named(import("@/features/cockpit/admin/JobsOverlay"), "JobsOverlay") },
  "scheduled-tasks": { ...OVERLAY_ACCESS["scheduled-tasks"],
    load: () => named(import("@/features/cockpit/admin/ScheduledTasksOverlay"), "ScheduledTasksOverlay") },
  access: { ...OVERLAY_ACCESS.access,
    load: () => named(import("@/features/access/GrantsOverlay"), "GrantsOverlay") },
  archive: { ...OVERLAY_ACCESS.archive,
    load: () => named(import("@/features/archive/ArchiveOverlay"), "ArchiveOverlay") },
  federation: { ...OVERLAY_ACCESS.federation,
    load: () => named(import("@/features/cockpit/admin/FederationOverlay"), "FederationOverlay") },
  // /zahnfee = Auswertung (frühere Seite), /zahnfee-config = Admin-Kachel (öffnet tab=einstellungen).
  zahnfee: { ...OVERLAY_ACCESS.zahnfee,
    load: () => named(import("@/features/cockpit/admin/ZahnfeeOverlay"), "ZahnfeeOverlay") },
  "agent-rights": { ...OVERLAY_ACCESS["agent-rights"],
    load: () => named(import("@/features/cockpit/admin/AgentRightsOverlay"), "AgentRightsOverlay") },
  // Recherche-Quellen für fetch_url (Review-Welle 3, W3c): nur Admin wie die Backend-Route.
  "research-apis": { ...OVERLAY_ACCESS["research-apis"],
    load: () => named(import("@/features/research/ResearchApisOverlay"), "ResearchApisOverlay") },
  // Erststart-Assistent „Erste Einrichtung“ (E6): eigener Chunk, öffnet sich auf der Startseite von selbst.
  setup: { ...OVERLAY_ACCESS.setup,
    load: () => named(import("@/features/setup/SetupOverlay"), "SetupOverlay") },
}

export const OVERLAY_IDS = Object.keys(OVERLAYS) as OverlayId[]

export function isOverlayId(value: string | null | undefined): value is OverlayId {
  return typeof value === "string" && Object.prototype.hasOwnProperty.call(OVERLAYS, value)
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
