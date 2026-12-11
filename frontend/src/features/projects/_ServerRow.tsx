import type { CSSProperties } from "react"
import { Box, ExternalLink, HardDrive, Loader2, ShieldAlert, ShieldCheck, Trash2 } from "lucide-react"
import { Link } from "react-router-dom"
import { useTranslation } from "react-i18next"
import { rgbFor } from "@/shared/colors"
import type { ProjectServer } from "./types"

interface Props {
  server: ProjectServer
  busy: boolean
  onUnassign: () => void
  /** Nur für HydraHive-Admins gesetzt: privilegierten Container für Agenten freigeben/entziehen. */
  onAgentPrivileged?: (allowed: boolean) => void
}

/** Was Projekt-Agenten mit diesem Container dürfen (gleiche Prüfung wie die Shell-Sperre, Ziel testbetrieb E1). */
export function agentAccess(s: ProjectServer): { key: string; ok: boolean } | null {
  if (s.kind !== "container" || !s.agent_safety) return null
  if (s.agent_safety === "ok") return { key: "servers.agent_ok", ok: true }
  if (s.agent_privileged_ok) return { key: "servers.agent_privileged_allowed", ok: true }
  return { key: s.agent_safety === "privileged" ? "servers.agent_privileged_blocked" : "servers.agent_unsafe", ok: false }
}

export function ServerRow({ server, busy, onUnassign, onAgentPrivileged }: Props) {
  const { t } = useTranslation("projects")
  const Icon = server.kind === "vm" ? HardDrive : Box
  const tone = server.actual_state === "running" ? "emerald" :
               server.actual_state === "error" ? "rose" : "zinc"
  const tonePill: Record<string, string> = {
    emerald: "bg-emerald-500/[8%] border-emerald-500/20 text-emerald-300",
    rose: "bg-rose-500/[8%] border-rose-500/20 text-rose-300",
    zinc: "bg-zinc-500/[8%] border-zinc-500/20 text-zinc-400",
  }
  const detailHref = server.kind === "vm" ? `/vms/${server.id}` : `/containers/${server.id}`
  const access = agentAccess(server)
  const canToggle = onAgentPrivileged && server.kind === "container" && !!server.agent_safety
    && server.agent_safety !== "ok"

  return (
    <div className="px-3 py-2 box overflow-hidden" style={{ "--c": rgbFor("/vms") } as CSSProperties}>
      <div className="flex items-center gap-2">
        <Icon size={14} className="text-violet-300 flex-shrink-0" />
        <div className="flex-1 min-w-0">
          <p className="text-sm text-zinc-200 truncate">{server.name}</p>
          <p className="text-[10px] text-zinc-500 truncate">
            {server.kind.toUpperCase()} · {server.cpu ?? "?"} CPU · {server.ram_mb ?? "?"} MB
            {server.kind === "vm" && server.disk_gb && ` · ${server.disk_gb} GB`}
            {server.kind === "container" && server.image && ` · ${server.image}`}
          </p>
        </div>
        <span className={`px-2 py-0.5 rounded-full border text-[10px] ${tonePill[tone]}`}>
          {server.actual_state}
        </span>
        <Link to={detailHref} className="p-1.5 rounded text-zinc-500 hover:text-violet-300 hover:bg-violet-500/10"
          title={t("servers.open_detail")}>
          <ExternalLink size={12} />
        </Link>
        <button onClick={onUnassign} disabled={busy}
          className="p-1.5 rounded text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10 disabled:opacity-30"
          title={t("servers.unassign")}>
          {busy ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />}
        </button>
      </div>
      {access && (
        <div className="mt-1.5 flex items-center gap-2 pl-6">
          {access.ok
            ? <ShieldCheck size={12} className="text-emerald-400 flex-shrink-0" />
            : <ShieldAlert size={12} className="text-amber-400 flex-shrink-0" />}
          <p className={`flex-1 text-[11px] ${access.ok ? "text-zinc-400" : "text-amber-300"}`}>
            {t(access.key)}{server.agent_reason ? ` – ${server.agent_reason}` : ""}
          </p>
          {canToggle && (
            <button disabled={busy}
              onClick={() => {
                const allow = !server.agent_privileged_ok
                if (allow && !confirm(t("servers.agent_allow_confirm"))) return
                onAgentPrivileged(allow)
              }}
              className="rounded border border-zinc-700 px-2 py-0.5 text-[10px] text-zinc-300 hover:border-violet-500/50 hover:text-violet-200 disabled:opacity-30">
              {server.agent_privileged_ok ? t("servers.agent_revoke") : t("servers.agent_allow")}
            </button>
          )}
        </div>
      )}
    </div>
  )
}
