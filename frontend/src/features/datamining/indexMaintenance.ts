import { registerLazyTexts } from "@/i18n/lazyTexts"
import de from "@/i18n/locales/de/dataminingIndex.json"
import en from "@/i18n/locales/en/dataminingIndex.json"
import type { FulltextBackfillResult, IndexCoverage, IndexSyncResult } from "./types"

/**
 * Suchindex pflegen im Datamining-Admin-Bereich (Review-Welle 3, W3c, R10).
 * Reine Text-Logik getrennt von der Komponente (testbar ohne DOM).
 */
export const INDEX_NS = "dataminingIndex"
registerLazyTexts(INDEX_NS, { de, en })

type T = (key: string, opts?: Record<string, unknown>) => string

/** Backend-Grund ohne Spiegel (datamining_fulltext.py). */
export const REASON_MIRROR_INACTIVE = "Mirror nicht aktiv"

export type Outcome = { tone: "ok" | "warn" | "error"; text: string }

/** {ok:false, reason} verständlich: bekannter Grund übersetzt, sonst Grund wörtlich. */
export function notRunText(reason: string | undefined, t: T): string {
  if (!reason || reason === REASON_MIRROR_INACTIVE) return t("reason_mirror_inactive")
  return t("reason_other", { reason })
}

export function syncOutcome(r: IndexSyncResult, t: T): Outcome {
  if (!r.ok) return { tone: "warn", text: notRunText(r.reason, t) }
  return {
    tone: "ok",
    text: r.full_build
      ? t("sync_done_full", { refreshed: r.refreshed })
      : t("sync_done", { refreshed: r.refreshed, rounds: r.rounds }),
  }
}

export function backfillOutcome(r: FulltextBackfillResult, t: T): Outcome {
  if (!r.ok) return { tone: "warn", text: notRunText(r.reason, t) }
  return { tone: "ok", text: t("backfill_done", { written: r.written, calls: r.calls, no_base: r.no_base }) }
}

export function failedOutcome(e: unknown, t: T): Outcome {
  return { tone: "error", text: t("failed", { error: e instanceof Error ? e.message : String(e) }) }
}

/** Zeile für die Abdeckung; null-Abdeckung = lädt noch. */
export function coverageText(c: IndexCoverage | null, error: string | null, t: T): string {
  if (error) return t("coverage_error", { error })
  if (!c) return t("coverage_loading")
  if (!c.active) return t("coverage_inactive")
  if (c.missing === 0 && c.stale === 0) return t("coverage_complete", { docs: c.docs })
  return t("coverage", { docs: c.docs, missing: c.missing, stale: c.stale })
}
