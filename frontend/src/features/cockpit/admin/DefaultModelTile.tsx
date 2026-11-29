import { Brain } from "lucide-react"
import { useTranslation } from "react-i18next"
import { TileIcon } from "@/shared/brand/TileIcon"

interface Props {
  /** undefined = lädt noch, "" = nicht gesetzt. */
  model: string | undefined
  onOpen: () => void
}

/** Kachel „Standardmodell“ im Admin-Cockpit (Review-Welle 2, E7): zeigt das Chat-Standardmodell, Klick öffnet das LLM-Fenster. */
export function DefaultModelTile({ model, onOpen }: Props) {
  const { t } = useTranslation("llm")
  const value = model === undefined ? "…" : model || t("cockpit_tile.none")
  return (
    <button type="button" onClick={onOpen} title={t("cockpit_tile.hint")} data-default-model={model ?? ""}
      className="group flex items-center gap-2.5 rounded-[4px] border border-s-rand bg-s-innen p-2 text-left hover:border-s-rand-hover hover:bg-s-hebung">
      <TileIcon target="/llm" icon={Brain} />
      <span className="min-w-0">
        <span className="block text-sm font-bold leading-tight text-[#e8eef8]">{t("cockpit_tile.title")}</span>
        <span className="block truncate text-xs text-[#9aa7bc]">{value}</span>
      </span>
    </button>
  )
}
