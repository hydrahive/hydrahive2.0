import { useSearchParams } from "react-router-dom"
import { useTranslation } from "react-i18next"
import { ZahnfeeBriefing } from "@/features/zahnfee/ZahnfeeBriefing"
import { ZahnfeeConfig } from "@/features/zahnfee/ZahnfeeConfig"
import { ZAHNFEE_TABS, parseZahnfeeTab, type ZahnfeeTab } from "@/features/zahnfee/zahnfeeTabs"
import { AdminOverlay } from "./AdminOverlay"
import { AdminTabs } from "./ui"
import { ADMIN_OVERLAY_THEME } from "@/shared/brand/boxThemes"

/**
 * Zahnfee – das eine Fenster (Review-Welle 2, E4): Reiter „Auswertung“ (Briefing, „Jetzt laufen lassen“)
 * und „Einstellungen“. Auswahl über `?tab=`, Standard „auswertung“. Alte Adressen `/zahnfee` und
 * `/zahnfee-config` öffnen dieses Fenster (OverlayEntry bzw. Admin-Kachel mit tab=einstellungen).
 */
export function ZahnfeeOverlay({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation("zahnfee")
  const [searchParams, setSearchParams] = useSearchParams()
  const tab = parseZahnfeeTab(searchParams.get("tab"))

  function selectTab(next: ZahnfeeTab) {
    const params = new URLSearchParams(searchParams)
    params.set("tab", next)
    setSearchParams(params, { replace: true })
  }

  return (
    <AdminOverlay theme={ADMIN_OVERLAY_THEME["zahnfee"]} eyebrow="Admin" title={t("overlay_title")} onClose={onClose} maxWidthClass="max-w-3xl">
      <div className="space-y-4">
        <p className="text-sm text-[#9aa7bc]">{t("subtitle")}</p>
        <AdminTabs label={t("overlay_title")} idPrefix="zahnfee" active={tab} onSelect={selectTab}
          tabs={ZAHNFEE_TABS.map((id) => ({ id, label: t(`tabs.${id}`) }))}>
          {tab === "auswertung" && <ZahnfeeBriefing />}
          {tab === "einstellungen" && <ZahnfeeConfig />}
        </AdminTabs>
      </div>
    </AdminOverlay>
  )
}
