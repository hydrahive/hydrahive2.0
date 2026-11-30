import { Download } from "lucide-react"
import { useTranslation } from "react-i18next"
import { AdminAction } from "@/features/cockpit/admin/ui"

/** Knopf und Anleitung zum Herunterladen der Erweiterung (reine Anzeige; der Download selbst liegt in BrowserPairingSection). */
export function ExtensionDownload({ busy, onDownload }: { busy: boolean; onDownload: () => void }) {
  const { t } = useTranslation("profile")
  return (
    <div className="space-y-2">
      <AdminAction onClick={onDownload} disabled={busy}>
        <Download size={14} />{busy ? t("browser.download_busy") : t("browser.download")}
      </AdminAction>
      <ol className="list-decimal space-y-0.5 pl-5 text-xs text-[#9aa7bc]">
        <li>{t("browser.download_step1")}</li>
        <li>{t("browser.download_step2")}</li>
        <li>{t("browser.download_step3")}</li>
      </ol>
    </div>
  )
}
