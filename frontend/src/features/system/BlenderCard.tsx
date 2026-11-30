import { useEffect, useRef } from "react"
import { Box, CheckCircle2, Download, Lock, Trash2, X, XCircle } from "lucide-react"
import { useTranslation } from "react-i18next"
import { AdminAction, AdminCodeBlock, AdminFeedback, AdminPanel, AdminStatus } from "@/features/cockpit/admin/ui"
import { gib } from "./localMediaApi"
import { useBlender } from "./useBlender"

/** Karte „3D / Blender“: Blender (headless) für Agenten, nur bei NVIDIA-Grafikkarte mit genug Speicher. */
export function BlenderCard() {
  const { t } = useTranslation("system")
  const { t: tCommon } = useTranslation("common")
  const bl = useBlender()
  const logRef = useRef<HTMLDivElement>(null)
  const s = bl.status

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight
  }, [bl.log])

  const badge = s ? (
    <AdminStatus tone={s.installed ? "success" : "neutral"} icon={s.installed ? CheckCircle2 : XCircle}>
      {s.installed ? t("blender.installed") : t("blender.not_installed")}
    </AdminStatus>
  ) : undefined

  const gpuLine = s?.gpu
    ? t("blender.gpu", { name: s.gpu.name, vram: (s.gpu.vram_mib / 1024).toFixed(1) })
    : t("blender.gpu_none")
  const blocked = s && !s.installed && s.blocked_reason
  const busy = bl.phase !== "idle" && bl.phase !== "confirm"
  const otherRunning = !!s?.running && !busy
  const verb = bl.action

  return (
    <AdminPanel title={t("blender.title")} description={t("blender.subtitle")} icon={Box}
      actions={badge} bodyClassName="space-y-3">
      {s && <p className="font-mono text-xs text-[#9aa7bc]">{gpuLine}</p>}
      {s && !s.installed && <p className="text-xs text-[#9aa7bc]">{t("blender.gpu_share")}</p>}

      {blocked && (
        <AdminFeedback tone="warning">
          <Lock size={11} className="mr-1 inline" />
          {t(`blender.blocked.${s.blocked_reason}`, {
            min: (s.min_vram_mib / 1024).toFixed(0), free: gib(s.free_bytes), need: gib(s.min_free_bytes),
          })}
        </AdminFeedback>
      )}

      {s && bl.phase === "idle" && (s.installed ? (
        <AdminAction onClick={() => bl.ask("uninstall")} tone="danger" disabled={!s.can_uninstall || otherRunning}>
          <Trash2 size={11} /> {t("blender.uninstall")}
        </AdminAction>
      ) : (
        <AdminAction onClick={() => bl.ask("install")} tone="primary" disabled={!s.can_install || otherRunning}
          title={blocked ? t("blender.blocked_title") : otherRunning ? t("blender.busy_title") : undefined}>
          <Download size={11} /> {t("blender.install", { size: gib(s.download_bytes) })}
        </AdminAction>
      ))}

      {bl.phase === "confirm" && s && (
        <div className="space-y-3">
          <AdminFeedback tone="warning">
            <p>{t(`blender.confirm_${verb}`, { size: gib(s.download_bytes), disk: gib(s.installed_bytes), free: gib(s.free_bytes) })}</p>
            <p className="mt-1 text-[#9aa7bc]">{t(`blender.confirm_${verb}_hint`)}</p>
          </AdminFeedback>
          <div className="flex justify-end gap-2">
            <AdminAction onClick={bl.close}>{tCommon("actions.cancel")}</AdminAction>
            <AdminAction onClick={bl.confirm} tone={verb === "install" ? "primary" : "danger"}>
              {t(`blender.confirm_${verb}_button`)}
            </AdminAction>
          </div>
        </div>
      )}

      {busy && (
        <div className="space-y-2">
          <div className="flex items-start gap-2">
            <div className="min-w-0 flex-1">
              {bl.phase === "running" && <AdminFeedback tone="warning" loading>{t(`blender.running_${verb}`)}</AdminFeedback>}
              {bl.phase === "done" && <AdminFeedback tone="success">{t(`blender.done_${verb}`)}</AdminFeedback>}
              {bl.phase === "failed" && <AdminFeedback tone="danger">{bl.error ?? t("blender.failed")}</AdminFeedback>}
            </div>
            {bl.phase !== "running" && (
              <AdminAction tone="ghost" className="px-2" aria-label={tCommon("actions.close")}
                title={tCommon("actions.close")} onClick={bl.close}>
                <X size={11} />
              </AdminAction>
            )}
          </div>
          <div ref={logRef} className="max-h-[260px] min-h-[120px] overflow-auto">
            <AdminCodeBlock className="min-h-[120px]">
              {bl.log.length > 0 ? bl.log.join("") : t("blender.log_empty")}
            </AdminCodeBlock>
          </div>
        </div>
      )}
    </AdminPanel>
  )
}
