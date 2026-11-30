import { Download } from "lucide-react"
import { useTranslation } from "react-i18next"
import { AdminAction, AdminConfirmDialog, AdminFeedback } from "@/features/cockpit/admin/ui"
import { gibPrecise, type LocalMediaModel } from "./localMediaApi"

interface Props {
  models: LocalMediaModel[]
  accepted: Record<string, boolean>
  asking: LocalMediaModel | null
  error: string | null
  busy: boolean
  onToggle: (id: string) => void
  onAsk: (m: LocalMediaModel | null) => void
  onCancel: () => void
  onLoad: () => void
}

/** Zusatzmodelle: nie ohne Lizenz-Häkchen und Bestätigung der Größe. */
export function LocalMediaModelsList({ models, accepted, asking, error, busy, onToggle, onAsk, onCancel, onLoad }: Props) {
  const { t } = useTranslation("system")
  const { t: tCommon } = useTranslation("common")
  if (models.length === 0) return null
  return (
    <div className="space-y-2 border-t border-white/10 pt-3" data-testid="local-media-models">
      <p className="text-xs font-semibold text-[#d4deeb]">{t("local_media.models.title")}</p>
      {error && <AdminFeedback tone="danger">{error}</AdminFeedback>}
      {models.map((m) => (
        <div key={m.id} data-model={m.id} data-state={m.state} className="space-y-1 text-xs text-[#9aa7bc]">
          <p className="text-[#d4deeb]">{m.name} · {gibPrecise(m.size_bytes)}{m.purpose ? ` · ${m.purpose}` : ""}</p>
          <p data-license>{t("local_media.models.license", { text: m.license })}</p>
          {m.state === "present" && <p>{t("local_media.models.present")}</p>}
          {m.state === "loading" && <AdminFeedback tone="warning" loading>{t("local_media.models.loading")}</AdminFeedback>}
          {m.state === "missing" && (
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-1">
                <input type="checkbox" checked={!!accepted[m.id]} onChange={() => onToggle(m.id)} />
                {t("local_media.models.accept")}
              </label>
              <AdminAction tone="primary" disabled={!accepted[m.id] || busy} onClick={() => onAsk(m)}>
                <Download size={11} /> {t("local_media.models.load")}
              </AdminAction>
            </div>
          )}
        </div>
      ))}
      {asking && (
        <AdminConfirmDialog title={t("local_media.models.confirm_title", { name: asking.name })}
          confirmLabel={t("local_media.models.confirm_button")} cancelLabel={tCommon("actions.cancel")}
          confirmTone="primary" onConfirm={onLoad} onClose={onCancel}>
          {t("local_media.models.confirm", { name: asking.name, size: gibPrecise(asking.size_bytes) })}
        </AdminConfirmDialog>
      )}
    </div>
  )
}
