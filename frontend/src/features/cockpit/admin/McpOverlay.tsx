import { useEffect, useState } from "react"
import { Plus, Server } from "lucide-react"
import { useTranslation } from "react-i18next"
import { useAuthStore } from "@/features/auth/useAuthStore"
import { mcpApi } from "@/features/mcp/api"
import { McpServerForm } from "@/features/mcp/McpServerForm"
import { NewMcpServerDialog } from "@/features/mcp/NewMcpServerDialog"
import { QuickAddPanel } from "@/features/mcp/QuickAddPanel"
import type { McpServer } from "@/features/mcp/types"
import { CockpitButton } from "../CockpitButton"
import { AdminOverlay } from "./AdminOverlay"
import { ADMIN_OVERLAY_THEME } from "@/shared/brand/boxThemes"

/**
 * MCP-Server – das eine Fenster (Review-Welle 2, E3). Lesen dürfen alle (Backend require_auth),
 * anlegen/ändern/löschen/verbinden nur Admins (require_admin). Nicht-Admins sehen die Server im
 * Lesemodus und können sie im Agent-Editor ihren Agenten zuweisen. Ersetzt die frühere Seite /mcp.
 */
export function McpOverlay({ onClose, initialServers = [] }: { onClose: () => void; initialServers?: McpServer[] }) {
  const { t } = useTranslation("mcp")
  const readOnly = useAuthStore((s) => s.role) !== "admin"
  // initialServers: Startwert (Tests); geladen wird immer über mcpApi.list().
  const [servers, setServers] = useState<McpServer[]>(initialServers)
  const [activeId, setActiveId] = useState<string | null>(initialServers[0]?.id ?? null)
  const [showNew, setShowNew] = useState(false)

  async function loadServers(selectId?: string) {
    const list = await mcpApi.list()
    setServers(list)
    if (selectId) setActiveId(selectId)
    // Im Lesemodus gibt es kein „Schnell hinzufügen“: immer einen Server zeigen, wenn es einen gibt.
    else setActiveId((cur) => cur ?? (list.length > 0 ? list[0].id : null))
  }
  useEffect(() => { loadServers().catch(() => {}) }, [])

  function handleSaved(updated: McpServer) {
    setServers((cur) => cur.map((s) => (s.id === updated.id ? updated : s)))
  }
  function handleDeleted() {
    if (!activeId) return
    setServers((cur) => cur.filter((s) => s.id !== activeId))
    setActiveId(null)
  }
  function handleCreated(id: string) { setShowNew(false); loadServers(id) }

  const active = servers.find((s) => s.id === activeId) ?? null

  return (
    <AdminOverlay theme={ADMIN_OVERLAY_THEME["mcp"]}
      eyebrow={readOnly ? t("overlay.read_only_badge") : "Admin"}
      title={t("overlay.overlay_title")}
      onClose={onClose}
      maxWidthClass="max-w-5xl"
      headerActions={readOnly ? undefined : (
        <CockpitButton tone="primary" onClick={() => setShowNew(true)} data-mcp-new="1">
          <Plus size={12} className="mr-1 inline" />{t("overlay.new_server")}
        </CockpitButton>
      )}
    >
      <div className="grid gap-4 md:grid-cols-[220px_1fr]">
        {/* Server-Liste */}
        <aside className="space-y-1.5">
          {!readOnly && (
            <button type="button" onClick={() => setActiveId(null)} data-mcp-quick-add="1"
              className={`flex w-full items-center gap-2 rounded-[4px] border px-3 py-2 text-left text-xs font-medium transition-colors ${
                activeId === null ? "border-s-rand-hover bg-s-innen text-[#e8eef8]" : "border-s-rand bg-s-innen text-[#9aa7bc] hover:border-s-rand-hover hover:text-[#e8eef8]"
              }`}>
              <Plus size={13} /> {t("overlay.quick_add_entry")}
            </button>
          )}
          {servers.length === 0 ? (
            <p className="py-6 text-center text-xs text-[#9aa7bc]">{t("overlay.no_servers_yet")}</p>
          ) : (
            servers.map((s) => (
              <button type="button" key={s.id} onClick={() => setActiveId(s.id)} data-mcp-server={s.id}
                className={`flex w-full items-start gap-2 rounded-[4px] border px-3 py-2 text-left transition-colors ${
                  s.id === activeId ? "border-s-rand-hover bg-s-innen" : "border-s-rand bg-s-innen hover:border-s-rand-hover"
                }`}>
                <Server size={13} className="mt-0.5 shrink-0 text-[#69d7ff]" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-xs font-medium text-[#e8eef8]">{s.name || s.id}</span>
                  <span className="mt-0.5 block truncate font-mono text-[10px] text-[#9aa7bc]">{s.id}</span>
                </span>
              </button>
            ))
          )}
        </aside>

        {/* Detail: Formular (im Lesemodus schreibgeschützt), QuickAdd nur für Admins */}
        <main className="min-w-0">
          {active ? (
            <McpServerForm key={active.id} server={active} readOnly={readOnly} onSaved={handleSaved} onDeleted={handleDeleted} />
          ) : readOnly ? (
            <p className="text-sm text-[#9aa7bc]" data-mcp-readonly-hint="1">{t("admin_only_hint")}</p>
          ) : (
            <QuickAddPanel existingIds={new Set(servers.map((s) => s.id))} onCreated={handleCreated} />
          )}
        </main>
      </div>

      {!readOnly && showNew && <NewMcpServerDialog onClose={() => setShowNew(false)} onCreated={handleCreated} />}
    </AdminOverlay>
  )
}
