import { api } from "@/shared/api-client"
import type { DmEvent, DmSession, DmSessionDetail, FulltextBackfillResult, IndexCoverage, IndexSyncResult } from "./types"

export interface SearchParams {
  q: string
  event_type?: string
  agent_name?: string
  username?: string
  from_date?: string
  to_date?: string
  semantic?: boolean
  limit?: number
}

export const dataminingApi = {
  events: (limit = 100) =>
    api.get<{ active: boolean; events: DmEvent[] }>(`/datamining/events?limit=${limit}`),

  search: (p: SearchParams) => {
    const qs = new URLSearchParams()
    for (const [k, v] of Object.entries(p)) {
      if (v !== undefined && v !== "" && v !== null && v !== false) {
        qs.set(k, String(v))
      }
    }
    if (p.semantic) qs.set("semantic", "true")
    return api.get<{ active: boolean; results: DmEvent[]; error: string | null }>(
      `/datamining/search?${qs}`
    )
  },

  sessions: (agent_name?: string, username?: string, limit = 50) => {
    const qs = new URLSearchParams({ limit: String(limit) })
    if (agent_name) qs.set("agent_name", agent_name)
    if (username) qs.set("username", username)
    return api.get<{ active: boolean; sessions: DmSession[] }>(`/datamining/sessions?${qs}`)
  },

  sessionDetail: (id: string) =>
    api.get<DmSessionDetail>(`/datamining/sessions/${id}`),

  embedStatus: () =>
    api.get<{
      active: boolean
      sessions: number
      total: number
      embedded: number
      pending: number
      model: string
      backfill_running: boolean
    }>("/datamining/embed/status"),

  triggerBackfill: () =>
    api.post<{ ok: boolean; reason?: string; model?: string }>("/datamining/embed/backfill", {}),

  resetEmbeddings: (event_type?: string) => {
    const qs = event_type ? `?event_type=${event_type}` : ""
    return api.post<{ ok: boolean; reset: number }>(`/datamining/embed/reset${qs}`, {})
  },

  triggerRechunk: () =>
    api.post<{ ok: boolean }>("/datamining/embed/rechunk", {}),

  // Gesamtindex + Volltext (datamining_fulltext.py, Admin; Review-Welle 3, W3c)
  indexCoverage: () => api.get<IndexCoverage>("/datamining/index/coverage"),
  indexSync: () => api.post<IndexSyncResult>("/datamining/index/sync", {}),
  fulltextBackfill: () => api.post<FulltextBackfillResult>("/datamining/fulltext/backfill", {}),

  startExport: () =>
    api.post<{ ok: boolean; reason?: string }>("/datamining/export", {}),

  downloadExport: async (filename: string) => {
    const { useAuthStore } = await import("@/features/auth/useAuthStore")
    const token = useAuthStore.getState().token
    const res = await fetch("/api/datamining/export/download", {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!res.ok) throw new Error("Download fehlgeschlagen")
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement("a")
    a.href = url; a.download = filename; a.click()
    URL.revokeObjectURL(url)
  },

  exportStatus: () =>
    api.get<{ running: boolean; done: boolean; filename: string | null; size_mb: number; error: string | null }>(
      "/datamining/export/status"
    ),

  startImport: (file: File) => {
    const form = new FormData()
    form.append("file", file)
    return api.postForm<{ ok: boolean; reason?: string }>("/datamining/import", form)
  },

  importStatus: () =>
    api.get<{ running: boolean; done: boolean; error: string | null }>("/datamining/import/status"),

  startMergeImport: (file: File) => {
    const form = new FormData()
    form.append("file", file)
    return api.postForm<{ ok: boolean; reason?: string }>("/datamining/import-merge", form)
  },

  mergeImportStatus: () =>
    api.get<{ running: boolean; done: boolean; error: string | null }>("/datamining/import-merge/status"),

  startSqliteImport: () =>
    api.post<{ ok: boolean; reason?: string }>("/datamining/import/sqlite", {}),

  sqliteImportStatus: () =>
    api.get<{ running: boolean; sessions: number; messages: number; events: number; total_sessions: number }>(
      "/datamining/import/sqlite/status"
    ),

  // Weitere Quellen — Ein-Klick mit Backend-Defaults (#190)
  startGitImport: () =>
    api.post<{ ok: boolean; repo: string }>("/datamining/import/git", {}),
  startJsonlImport: () =>
    api.post<{ ok: boolean }>("/datamining/import/jsonl", {}),
  startLogsImport: () =>
    api.post<{ ok: boolean }>("/datamining/import/logs", {}),

  startShellImport: (file: File, username: string) => {
    const form = new FormData()
    form.append("file", file)
    return api.postForm<{ ok: boolean; inserted?: number; reason?: string }>(
      `/datamining/import/shell-history?username=${encodeURIComponent(username)}`, form
    )
  },

  importGithub: (owner: string, repo: string, token: string) =>
    api.post<{ ok: boolean; inserted: number; source: string }>("/datamining/import/github", { owner, repo, token }),

  importGitea: (owner: string, repo: string, base_url: string, token: string) =>
    api.post<{ ok: boolean; inserted: number; source: string }>("/datamining/import/gitea", { owner, repo, base_url, token }),

  graph: () => api.get<unknown>("/datamining/graph"),

  statsLatest: (count = 10) =>
    api.get<{ sessions: StatsSession[] }>(`/datamining/stats/latest?count=${count}`),

  statsDaily: (agent_id?: string, days = 14) => {
    const qs = new URLSearchParams({ days: String(days) })
    if (agent_id) qs.set("agent_id", agent_id)
    return api.get<{ days: StatsDay[] }>(`/datamining/stats/daily?${qs}`)
  },

  statsSession: (session_id: string) =>
    api.get<StatsSessionDetail>(`/datamining/stats/session/${session_id}`),

  statsAgent: (agent_id: string, days = 7) =>
    api.get<StatsAgent>(`/datamining/stats/agent/${agent_id}?days=${days}`),
}

export interface StatsSession {
  session_id: string
  agent_id: string
  user_id: string
  title: string | null
  status: string
  updated_at: string
  message_count: number
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  cache_hit_pct: number
}

export interface StatsDay {
  date: string
  session_count: number
  input_tokens: number
  output_tokens: number
  cache_creation_tokens: number
  cache_read_tokens: number
  cache_hit_pct: number
}

export interface StatsSessionDetail {
  session_id: string
  title: string | null
  agent_id: string
  status: string
  created_at: string
  updated_at: string
  message_count: number
  input_tokens: number
  output_tokens: number
  cache_creation_tokens: number
  cache_read_tokens: number
  cache_hit_pct: number
  tool_call_count: number
  compaction_count: number
}

export interface StatsAgent {
  agent_id: string
  days: number
  session_count: number
  total_input_tokens: number
  total_output_tokens: number
  total_cache_creation_tokens: number
  total_cache_read_tokens: number
  avg_input_tokens_per_session: number
  cache_hit_pct: number
  top_tools: { tool: string; count: number }[]
}
