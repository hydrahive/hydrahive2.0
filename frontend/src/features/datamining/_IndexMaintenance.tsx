import { useCallback, useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { DatabaseZap, FileText } from "lucide-react"
import { dataminingApi } from "./api"
import {
  INDEX_NS, backfillOutcome, coverageText, failedOutcome, syncOutcome, type Outcome,
} from "./indexMaintenance"
import type { IndexCoverage } from "./types"

type Action = "sync" | "backfill"

const actionBtn = "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-white/[4%] hover:bg-white/[8%] text-zinc-400 hover:text-zinc-200 disabled:opacity-40 transition-colors"
const TONE = { ok: "text-emerald-400", warn: "text-amber-300", error: "text-rose-400" } as const

interface ViewProps {
  coverage: IndexCoverage | null
  coverageError: string | null
  running: Action | null
  outcome: { action: Action; result: Outcome } | null
  onSync: () => void
  onBackfill: () => void
}

/** Darstellung ohne Laden (testbar): Abdeckung, zwei Knöpfe, Lade-/Ergebnis-/Fehlerzeile. */
export function IndexMaintenanceView({ coverage, coverageError, running, outcome, onSync, onBackfill }: ViewProps) {
  const { t } = useTranslation(INDEX_NS)
  return (
    <div data-dm-index="1" className="flex flex-col gap-1.5 rounded-lg border border-white/[6%] bg-white/[2%] px-3 py-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-zinc-300">{t("title")}</span>
        <span data-dm-coverage={coverageError ? "error" : !coverage ? "loading" : coverage.active ? "active" : "inactive"}
          className={`text-xs ${coverageError ? "text-rose-400" : "text-zinc-500"}`}>
          {coverageText(coverage, coverageError, t)}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" data-dm-action="sync" onClick={onSync} disabled={running !== null}
          title={t("sync_hint")} className={actionBtn}>
          <DatabaseZap size={12} />
          {running === "sync" ? t("running") : t("sync")}
        </button>
        <button type="button" data-dm-action="backfill" onClick={onBackfill} disabled={running !== null}
          title={t("backfill_hint")} className={actionBtn}>
          <FileText size={12} />
          {running === "backfill" ? t("running") : t("backfill")}
        </button>
        {outcome && running === null && (
          <span role="status" data-dm-outcome={outcome.result.tone} data-dm-outcome-action={outcome.action}
            className={`text-xs ${TONE[outcome.result.tone]}`}>
            {outcome.result.text}
          </span>
        )}
      </div>
    </div>
  )
}

/** Suchindex: Abdeckung (GET /index/coverage), „Index nachholen“, „Volltext nachtragen“ – nur Admin. */
export function IndexMaintenance() {
  const { t } = useTranslation(INDEX_NS)
  const [coverage, setCoverage] = useState<IndexCoverage | null>(null)
  const [coverageError, setCoverageError] = useState<string | null>(null)
  const [running, setRunning] = useState<Action | null>(null)
  const [outcome, setOutcome] = useState<ViewProps["outcome"]>(null)

  const loadCoverage = useCallback(() => {
    dataminingApi.indexCoverage()
      .then((c) => { setCoverage(c); setCoverageError(null) })
      .catch((e: unknown) => setCoverageError(e instanceof Error ? e.message : String(e)))
  }, [])

  useEffect(() => { loadCoverage() }, [loadCoverage])

  async function run(action: Action) {
    setRunning(action)
    setOutcome(null)
    try {
      const result = action === "sync"
        ? syncOutcome(await dataminingApi.indexSync(), t)
        : backfillOutcome(await dataminingApi.fulltextBackfill(), t)
      setOutcome({ action, result })
    } catch (e) {
      setOutcome({ action, result: failedOutcome(e, t) })
    } finally {
      setRunning(null)
      loadCoverage()
    }
  }

  return (
    <IndexMaintenanceView coverage={coverage} coverageError={coverageError} running={running} outcome={outcome}
      onSync={() => void run("sync")} onBackfill={() => void run("backfill")} />
  )
}
