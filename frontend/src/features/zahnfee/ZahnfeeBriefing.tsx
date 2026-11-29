import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { Loader2, Play } from "lucide-react"
import { zahnfeeApi, type Briefing } from "./api"

function Section({ title, content, accent }: { title: string; content: string; accent: string }) {
  if (!content) return null
  return (
    <div className={`rounded-xl border p-4 ${accent}`}>
      <p className="text-xs font-semibold uppercase tracking-wider mb-2 opacity-70">{title}</p>
      <p className="text-sm whitespace-pre-wrap leading-relaxed">{content}</p>
    </div>
  )
}

function BriefingPreview({ briefing }: { briefing: Briefing }) {
  const { t } = useTranslation("zahnfee")
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-zinc-500">
        {t("briefing.generated_at")}: {new Date(briefing.generated_at).toLocaleString()} · {t("briefing.date")}: {briefing.date}
      </p>
      {briefing.error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4">
          <p className="text-xs font-semibold text-rose-400 mb-1">{t("briefing.error")}</p>
          <p className="text-sm text-rose-300 font-mono">{briefing.error}</p>
        </div>
      )}
      <Section title={t("briefing.sections.open")} content={briefing.open_items} accent="border-amber-500/20 bg-amber-500/5 text-amber-200" />
      <Section title={t("briefing.sections.went_well")} content={briefing.went_well} accent="border-emerald-500/20 bg-emerald-500/5 text-emerald-200" />
      <Section title={t("briefing.sections.went_badly")} content={briefing.went_badly} accent="border-rose-500/20 bg-rose-500/5 text-rose-200" />
      <Section title={t("briefing.sections.today")} content={briefing.today} accent="border-violet-500/20 bg-violet-500/5 text-violet-200" />
    </div>
  )
}

/**
 * Zahnfee – Auswertung (das tägliche Briefing, „Jetzt laufen lassen“). Früher die Seite /zahnfee,
 * seit Welle 2 (E4) der Reiter „Auswertung“ im Zahnfee-Fenster.
 */
export function ZahnfeeBriefing() {
  const { t } = useTranslation("zahnfee")
  const [briefing, setBriefing] = useState<Briefing | null>(null)
  const [running, setRunning] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    zahnfeeApi.briefing()
      .then((r) => setBriefing(r.briefing))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  async function runNow() {
    setRunning(true)
    try {
      const r = await zahnfeeApi.run()
      setBriefing(r.briefing)
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="flex flex-col gap-4" data-zahnfee-briefing="1">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-zinc-300">{t("briefing.title")}</h3>
        <button
          type="button"
          onClick={runNow}
          disabled={running}
          data-zahnfee-run="1"
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 disabled:opacity-40 text-white text-xs font-medium transition-colors"
        >
          {running ? <Loader2 size={12} className="animate-spin" /> : <Play size={12} />}
          {running ? t("briefing.running") : t("briefing.run_now")}
        </button>
      </div>
      {loading ? (
        <div className="flex items-center justify-center py-10">
          <Loader2 size={18} className="animate-spin text-zinc-500" />
        </div>
      ) : briefing ? (
        <BriefingPreview briefing={briefing} />
      ) : (
        <p className="text-sm text-zinc-500 italic">{t("briefing.empty")}</p>
      )}
    </div>
  )
}
