export type ProjectRole = "read" | "write" | "admin"

export interface ProjectMember {
  username: string
  role: ProjectRole
}

export interface Project {
  id: string
  name: string
  description: string
  notes: string
  tags: string[]
  mcp_server_ids: string[]
  allowed_plugins: string[]
  allowed_specialists: string[]
  /** Verknüpfte Projekte – nur lesen (docs/specs/linked-projects.md). */
  linked_projects?: string[]
  has_webhook_secret?: boolean
  webhook_secret_auto?: boolean
  git_repos?: Record<string, { has_token: boolean }>
  members: ProjectMember[]
  agent_id: string
  status: "active" | "paused" | "archived"
  created_at: string
  updated_at: string
  created_by: string
  git_initialized: boolean
  execution_mode?: "host" | "container" | "unavailable"
}

export interface ProjectCreate {
  name: string
  description: string
  members: (string | ProjectMember)[]
  /** Agenten-Template des Projekt-Agenten (docs/specs/agent-templates.md). */
  template: string
  init_git: boolean
}

export interface ProjectSession {
  id: string
  agent_id: string
  user_id: string
  project_id: string
  title: string | null
  status: string
  created_at: string
  updated_at: string
}

export interface ProjectGitStatus {
  initialized: boolean
  branch?: string
  remote_url?: string | null
  ahead?: number
  behind?: number
  commits?: { hash: string; subject: string; author: string; date: string }[]
}

export interface ProjectGitRepo {
  name: string
  status: ProjectGitStatus
  has_token: boolean
}

export interface ProjectGiteaStatus {
  configured: boolean
  remote_name: string
  remote_present: boolean
  remote_url: string | null
  repo_name: string
  owner: string | null
  repo_exists: boolean
  web_url: string | null
}

export type ServerKind = "vm" | "container"

export interface ProjectServer {
  kind: ServerKind
  id: string
  name: string
  owner: string
  desired_state: string
  actual_state: string
  cpu: number | null
  ram_mb: number | null
  network_mode: string
  project_id: string | null
  // VM-only
  disk_gb?: number
  // Container-only
  image?: string
  /** Admin hat Agenten diesen privilegierten Container erlaubt (gilt bis zur nächsten Zuweisungsänderung). */
  agent_privileged_ok?: boolean
  /** Live-Prüfung für Projekt-Agenten: ok | privileged | unsafe (nur bei zugewiesenen Containern). */
  agent_safety?: "ok" | "privileged" | "unsafe"
  /** Konkreter Grund der Sperre (Gerät/Einstellung), leer wenn ok. */
  agent_reason?: string
}

export type MountState = "unmounted" | "mounting" | "mounted" | "error"

/** Butler-Webhook des Projekts; Secret nur für Projekt-Admins sichtbar. */
export interface ProjectWebhook {
  url_path: string
  secret: string
  /** true: das Secret wurde beim Update automatisch erzeugt (Altprojekt) – Hinweis im Cockpit. */
  auto_generated?: boolean
}

export interface SmbMount {
  id: string
  name: string
  host: string
  share: string
  subpath: string | null
  credential: string | null
  read_only: boolean
  options: string | null
  project_id: string | null
  mount_state: MountState
  last_error_code: string | null
  created_at: string
  updated_at: string
}

export interface SmbMountCreate {
  name: string
  host: string
  share: string
  subpath?: string | null
  credential?: string | null
  read_only?: boolean
  options?: string | null
}

export interface ProjectStats {
  total_sessions: number
  active_sessions: number
  total_messages: number
  total_tokens: number
  last_activity: string | null
}

export interface ProjectAuditEntry {
  id: string
  project_id: string
  user: string
  action: string
  target: string | null
  details: Record<string, unknown> | null
  created_at: string
}

export type ProjectAuditAction =
  | "project_updated"
  | "member_added"
  | "member_removed"
  | "member_role_changed"
  | "server_assigned"
  | "server_unassigned"
