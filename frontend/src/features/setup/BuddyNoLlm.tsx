// Buddy ohne Sprachmodell (409 llm_not_configured, Etappe E1): Hinweis statt Seitenfehler (E7).
// Admins bekommen einen Link zur ersten Einrichtung auf der Startseite.
import { useTranslation } from "react-i18next"
import { SETUP_NS } from "./setupTexts"

/** Ziel des Admin-Links: Startseite mit geöffnetem Assistenten. */
export const SETUP_LINK = "/start?section=setup"

export function BuddyNoLlm({ isAdmin, onSetup }: { isAdmin: boolean; onSetup: () => void }) {
  const { t } = useTranslation(SETUP_NS)
  return (
    <div role="status" data-buddy-no-llm={isAdmin ? "admin" : "user"}
      className="flex min-h-[60vh] flex-col items-center justify-center gap-3 p-6 text-center">
      <img src="/startdesk/koepfe/hydra-voll.webp" alt="" aria-hidden="true" draggable={false} className="h-24 w-auto select-none opacity-90" />
      <p className="text-base font-bold text-[#e8eef8]">{t("buddy.unavailable")}</p>
      <p className="max-w-md text-sm text-[#9aa7bc]">{t(isAdmin ? "buddy.admin_hint" : "buddy.user_hint")}</p>
      {isAdmin && (
        <button type="button" onClick={onSetup} data-setup-open="1"
          className="rounded-[4px] border border-[#69d7ff]/45 bg-[#163248] px-3 py-1.5 text-xs font-bold text-[#c8f2ff] hover:border-[#69d7ff]/70 hover:bg-[#1b3d56]">
          {t("actions.setup_now")}
        </button>
      )}
    </div>
  )
}
