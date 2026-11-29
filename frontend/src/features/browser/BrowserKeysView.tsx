import { RefreshCw } from "lucide-react"
import { useTranslation } from "react-i18next"
import { AdminAction, AdminFeedback } from "@/features/cockpit/admin/ui"
import type { BrowserKey } from "./api"
import { BrowserKeyList } from "./BrowserKeyList"
import type { PairingState } from "./pairingState"

/** Liste der gekoppelten Browser. Ein Ladefehler darf nie wie eine leere Liste aussehen: Wer prüfen will, ob ein
 *  verlorener Rechner noch gekoppelt ist, würde sonst eine falsche Entwarnung lesen. */
export function BrowserKeysView({
  load, keys, onRemove, onRetry,
}: { load: PairingState["load"]; keys: BrowserKey[]; onRemove: (key: BrowserKey) => void; onRetry: () => void }) {
  const { t } = useTranslation("profile")
  if (load === "loading") return <AdminFeedback loading>{t("browser.loading")}</AdminFeedback>
  if (load === "error") {
    return (
      <div className="space-y-2">
        <AdminFeedback tone="danger">{t("browser.load_failed")}</AdminFeedback>
        <AdminAction onClick={onRetry}><RefreshCw size={14} />{t("browser.retry")}</AdminAction>
      </div>
    )
  }
  return <BrowserKeyList keys={keys} onRemove={onRemove} />
}
