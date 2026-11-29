import { Copy } from "lucide-react"
import { useTranslation } from "react-i18next"
import { AdminAction, AdminCodeBlock, AdminFeedback } from "@/features/cockpit/admin/ui"
import type { PairingCode } from "./api"

/** Zeigt einen frischen Kopplungs-Code mit Ablaufzeit. Der Code ist einmalig und wird nach dem Schließen nicht mehr gezeigt. */
export function PairingCodeBox({
  code, copied, onCopy, onDismiss,
}: { code: PairingCode; copied: boolean; onCopy: () => void; onDismiss: () => void }) {
  const { t } = useTranslation("profile")
  return (
    <div className="space-y-3 rounded-[6px] border border-amber-500/25 bg-amber-500/[7%] p-3">
      <AdminFeedback tone="warning">
        {t("browser.code_once", { time: new Date(code.expires_at).toLocaleTimeString() })}
      </AdminFeedback>
      <div className="flex items-start gap-2">
        <AdminCodeBlock className="min-w-0 flex-1 break-all">{code.code}</AdminCodeBlock>
        <AdminAction onClick={onCopy} className="shrink-0 px-2" title={t("browser.copy")} aria-label={t("browser.copy")}>
          <Copy size={14} />
        </AdminAction>
      </div>
      {copied && <AdminFeedback tone="success">{t("browser.copied")}</AdminFeedback>}
      <AdminAction tone="ghost" onClick={onDismiss}>{t("browser.dismiss")}</AdminAction>
    </div>
  )
}
