// Dauerhafter Hinweis auf der Startseite (docs/specs/erststart-assistent.md, E7): steht da, solange kein
// Sprachmodell eingerichtet ist. Admins bekommen „Jetzt einrichten“ (öffnet ?section=setup), Nicht-Admins nur den Text.
// Bewusst klein: keine Register-/Fenster-Imports, damit die Startseite schlank bleibt.
import { TriangleAlert } from "lucide-react"
import { useTranslation } from "react-i18next"
import type { NoticeMode } from "./setupLogic"
import { SETUP_NS } from "./setupTexts"

export function SetupNotice({ mode, onSetup }: { mode: NoticeMode; onSetup: () => void }) {
  const { t } = useTranslation(SETUP_NS)
  if (mode === "none") return null
  return (
    <div role="status" data-setup-notice={mode}
      className="mt-4 flex flex-wrap items-center gap-3 rounded-[8px] border border-amber-400/35 bg-amber-500/10 px-4 py-3">
      <TriangleAlert size={18} className="shrink-0 text-amber-300" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-bold text-[#e8eef8]">{t("notice.title")}</p>
        <p className="text-xs text-[#c9d3e3]">{t(mode === "admin" ? "notice.admin" : "notice.user")}</p>
      </div>
      {mode === "admin" && (
        <button type="button" onClick={onSetup} data-setup-open="1"
          className="rounded-[4px] border border-[#69d7ff]/45 bg-[#163248] px-3 py-1.5 text-xs font-bold text-[#c8f2ff] hover:border-[#69d7ff]/70 hover:bg-[#1b3d56]">
          {t("actions.setup_now")}
        </button>
      )}
    </div>
  )
}
