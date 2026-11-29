export interface KnownAgent {
  agent_id: string
  name?: string
  type?: string | null
  owner?: string | null
  last_seen: string
  online?: boolean
  states: number
}

export interface AgentLinkStatus {
  configured: boolean
  connected: boolean
  /** Review F2: Einordnung des Kerns (core/src/hydrahive/agentlink/install_state.py). */
  state?: "connected" | "not_installed" | "disconnected" | "error"
  ws_connected?: boolean
  backend_reachable?: boolean
  last_error?: string | null
  url?: string
  ws_url?: string
  agent_id?: string
  handoff_timeout_s?: number
  known_agents?: KnownAgent[]
  reconnect_attempts?: number
  last_connect_at?: string | null
  pending_handoffs?: number
  dashboard_url?: string
}

/**
 * Review F2: Ton und Text-Schlüssel der Statusanzeige. „nicht installiert“ ist kein Fehler,
 * deshalb neutral statt rot (Tills Definition im Zieldokument Welle 1).
 */
export function agentLinkStateView(status: Pick<AgentLinkStatus, "connected" | "state">): {
  tone: "success" | "neutral" | "danger"
  labelKey: string
  notInstalled: boolean
} {
  if (status.connected) return { tone: "success", labelKey: "agentlink.connected", notInstalled: false }
  if (status.state === "not_installed") return { tone: "neutral", labelKey: "agentlink.not_installed", notInstalled: true }
  if (status.state === "error") return { tone: "danger", labelKey: "agentlink.state_error", notInstalled: false }
  return { tone: "danger", labelKey: "agentlink.disconnected", notInstalled: false }
}

export function relTime(iso: string, locale: string): string {
  if (!iso) return "—"
  const d = new Date(iso)
  if (isNaN(d.getTime())) return "—"
  const diffMs = Date.now() - d.getTime()
  const s = Math.round(diffMs / 1000)
  if (s < 60) return `${s}s`
  if (s < 3600) return `${Math.round(s / 60)}m`
  if (s < 86400) return `${Math.round(s / 3600)}h`
  return d.toLocaleDateString(locale)
}
