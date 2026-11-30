import { Globe, Trash2 } from "lucide-react"
import { useTranslation } from "react-i18next"
import { AdminAction } from "@/features/cockpit/admin/ui"
import type { BrowserKey } from "./api"

/** Gekoppelte Browser (reine Anzeige). Der Schlüssel selbst ist nie sichtbar, nur Name und Zeiten. */
export function BrowserKeyList({ keys, onRemove }: { keys: BrowserKey[]; onRemove: (key: BrowserKey) => void }) {
  const { t } = useTranslation("profile")
  if (keys.length === 0) return <p className="text-xs italic text-[#9aa7bc]">{t("browser.empty")}</p>
  return (
    <div className="space-y-1.5">
      {keys.map((key) => (
        <div key={key.key_id} className="flex items-center gap-3 rounded-[4px] border border-s-rand bg-s-tief px-3 py-2">
          <Globe size={13} className="shrink-0 text-[#69d7ff]" />
          <div className="min-w-0 flex-1">
            <span className="text-sm text-[#e8eef8]">{key.device_name}</span>
            <span className="ml-2 text-xs text-[#9aa7bc]">
              {t("browser.paired_on", { date: new Date(key.created_at).toLocaleDateString() })}
              {" · "}
              {key.last_seen_at
                ? t("browser.last_seen", { when: new Date(key.last_seen_at).toLocaleString() })
                : t("browser.never_seen")}
            </span>
          </div>
          <AdminAction tone="danger" className="shrink-0 px-2" onClick={() => onRemove(key)} title={t("browser.remove")} aria-label={t("browser.remove")}>
            <Trash2 size={13} />
          </AdminAction>
        </div>
      ))}
    </div>
  )
}
