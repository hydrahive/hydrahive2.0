import { HelpCircle } from "lucide-react"
import { lazy, Suspense, useState } from "react"
import { useTranslation } from "react-i18next"
import { adminActionClass } from "@/features/cockpit/admin/ui"
import type { HelpTopic } from "./help/loader"

// Der Drawer zieht Markdown + Syntax-Highlighting (refractor, ≈1 MB Quelle) nach.
// HelpButton steckt auf fast jeder Seite, daher den Drawer erst beim ersten
// Öffnen laden (Review 29.11.2026, Etappe B). Danach bleibt er gemountet.
const HelpDrawer = lazy(() => import("./HelpDrawer").then((m) => ({ default: m.HelpDrawer })))

interface Props {
  topic: HelpTopic
  className?: string
}

export function HelpButton({ topic, className }: Props) {
  const [open, setOpen] = useState(false)
  const [used, setUsed] = useState(false)
  const { t } = useTranslation("nav")
  return (
    <>
      <button
        type="button"
        onClick={() => { setUsed(true); setOpen(true) }}
        title={t("help_button")}
        aria-label={t("help_label")}
        className={adminActionClass("default", className)}
      >
        <HelpCircle size={14} />
        <span className="hidden sm:inline">{t("help_label")}</span>
      </button>
      {used && (
        <Suspense fallback={null}>
          <HelpDrawer topic={topic} open={open} onClose={() => setOpen(false)} />
        </Suspense>
      )}
    </>
  )
}
