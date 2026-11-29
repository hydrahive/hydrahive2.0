// Review-Welle 3, W3c (R10): Suchindex im Datamining-Admin-Bereich – Abdeckung, „Index nachholen“,
// „Volltext nachtragen“ mit Lade-/Ergebnis-/Fehlerzustand; {ok:false, reason} verständlich.
import { readFileSync } from "node:fs"
import { join } from "node:path"
import { renderToStaticMarkup } from "react-dom/server"
import { beforeEach, describe, expect, it, vi } from "vitest"
import de from "@/i18n/locales/de/dataminingIndex.json"
import en from "@/i18n/locales/en/dataminingIndex.json"

const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock("@/shared/api-client", () => ({ api: http }))
vi.mock("@/i18n", () => ({ default: { hasResourceBundle: () => true, addResourceBundle: vi.fn() } }))
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: tDe }) }))

/** Echte deutsche Texte mit {{platzhalter}} – so prüfen die Tests, was der Admin wirklich liest. */
function tDe(key: string, opts: Record<string, unknown> = {}): string {
  const raw = (de as Record<string, string>)[key] ?? key
  return raw.replace(/\{\{(\w+)\}\}/g, (_, k: string) => String(opts[k]))
}

import { dataminingApi } from "./api"
import {
  REASON_MIRROR_INACTIVE, backfillOutcome, coverageText, failedOutcome, notRunText, syncOutcome,
} from "./indexMaintenance"
import { IndexMaintenanceView } from "./_IndexMaintenance"
import type { IndexCoverage } from "./types"

const keys = (o: object) => Object.keys(o).sort()
type View = Parameters<typeof IndexMaintenanceView>[0]
const view = (p: Partial<View>) => renderToStaticMarkup(
  <IndexMaintenanceView coverage={null} coverageError={null} running={null} outcome={null}
    onSync={() => {}} onBackfill={() => {}} {...p} />)

beforeEach(() => { http.get.mockReset(); http.post.mockReset() })

describe("API-Pfade (datamining_fulltext.py)", () => {
  it("Abdeckung GET /datamining/index/coverage, Läufe per POST", async () => {
    http.get.mockResolvedValue({ active: false })
    http.post.mockResolvedValue({ ok: true })
    await dataminingApi.indexCoverage()
    await dataminingApi.indexSync()
    await dataminingApi.fulltextBackfill()
    expect(http.get).toHaveBeenCalledWith("/datamining/index/coverage")
    expect(http.post.mock.calls).toEqual([["/datamining/index/sync", {}], ["/datamining/fulltext/backfill", {}]])
  })
})

describe("{ok:false, reason} verständlich", () => {
  it("„Mirror nicht aktiv“ → „Datamining-Spiegel ist nicht aktiv“", () => {
    expect(notRunText(REASON_MIRROR_INACTIVE, tDe)).toBe("Nicht ausgeführt: Der Datamining-Spiegel ist nicht aktiv.")
    expect(syncOutcome({ ok: false, reason: "Mirror nicht aktiv" }, tDe))
      .toEqual({ tone: "warn", text: "Nicht ausgeführt: Der Datamining-Spiegel ist nicht aktiv." })
    expect(backfillOutcome({ ok: false, reason: "Mirror nicht aktiv" }, tDe).tone).toBe("warn")
  })
  it("unbekannter Grund wird wörtlich gezeigt, fehlender Grund wie Spiegel aus", () => {
    expect(notRunText("Pool belegt", tDe)).toBe("Nicht ausgeführt: Pool belegt")
    expect(notRunText(undefined, tDe)).toContain("Spiegel ist nicht aktiv")
  })
})

describe("Ergebnis- und Fehlertexte", () => {
  it("Index nachholen: Zähler; Voll-Aufbau eigener Text", () => {
    expect(syncOutcome({ ok: true, full_build: false, refreshed: 12, rounds: 1 }, tDe))
      .toEqual({ tone: "ok", text: "Index nachgeholt: 12 Dokumente neu gebaut in 1 Runden." })
    expect(syncOutcome({ ok: true, full_build: true, refreshed: 3, rounds: 1 }, tDe).text)
      .toBe("Index komplett neu aufgebaut, danach 3 Dokumente nachgeholt.")
  })
  it("Volltext nachtragen: geschriebene Stücke, Aufrufe, ohne Ursprung", () => {
    expect(backfillOutcome({ ok: true, calls: 50, no_base: 2, written: 7 }, tDe).text)
      .toBe("Volltext nachgetragen: 7 neue Stücke aus 50 Werkzeug-Aufrufen (2 ohne Ursprungseintrag).")
  })
  it("HTTP-Fehler → Fehlerzustand mit Meldung", () => {
    expect(failedOutcome(new Error("HTTP 500"), tDe)).toEqual({ tone: "error", text: "Fehlgeschlagen: HTTP 500" })
  })
})

describe("Abdeckung", () => {
  const c = (x: IndexCoverage | null, err: string | null = null) => coverageText(x, err, tDe)
  it("lädt / Spiegel aus / vollständig / Rückstand / Fehler", () => {
    expect(c(null)).toBe("Abdeckung wird geladen…")
    expect(c({ active: false })).toBe("Datamining-Spiegel ist nicht aktiv – kein Suchindex vorhanden.")
    expect(c({ active: true, docs: 500, missing: 0, stale: 0 })).toBe("500 Dokumente im Index · vollständig")
    expect(c({ active: true, docs: 500, missing: 4, stale: 2 })).toBe("500 Dokumente im Index · 4 fehlen · 2 veraltet")
    expect(c(null, "HTTP 403")).toBe("Abdeckung nicht abrufbar: HTTP 403")
  })
})

describe("Darstellung (Lade-, Ergebnis-, Fehlerzustand)", () => {
  it("Ruhe: beide Knöpfe aktiv mit Namen, Abdeckung lädt", () => {
    const out = view({})
    expect(out).toContain(">Index nachholen<")
    expect(out).toContain(">Volltext nachtragen<")
    expect(out).toContain('data-dm-coverage="loading"')
    expect(out).not.toContain('disabled=""')
    expect(out).not.toContain("data-dm-outcome")
  })
  it("läuft: der laufende Knopf zeigt „läuft…“, beide gesperrt, kein altes Ergebnis", () => {
    const out = view({ running: "sync", outcome: { action: "sync", result: { tone: "ok", text: "ALTES-ERGEBNIS" } } })
    expect(out).toMatch(/data-dm-action="sync"[^>]*disabled=""[^>]*>.*läuft…/)
    expect(out).toMatch(/data-dm-action="backfill"[^>]*disabled=""/)
    expect(out).not.toContain("ALTES-ERGEBNIS")
    expect(out).not.toContain("data-dm-outcome")
  })
  it("Ergebnis, Hinweis (ok:false) und Fehler mit eigener Farbe als Statuszeile", () => {
    for (const tone of ["ok", "warn", "error"] as const) {
      const out = view({ outcome: { action: "backfill", result: { tone, text: `T-${tone}` } } })
      expect(out).toContain(`data-dm-outcome="${tone}"`)
      expect(out).toContain('role="status"')
      expect(out).toContain(`T-${tone}`)
    }
  })
  it("Spiegel aus bzw. Fehler beim Laden der Abdeckung", () => {
    expect(view({ coverage: { active: false } })).toContain('data-dm-coverage="inactive"')
    expect(view({ coverageError: "HTTP 500" })).toContain('data-dm-coverage="error"')
  })
})

describe("Einbindung und Texte", () => {
  it("steckt im Admin-Bereich, der nur für Admins gerendert wird", () => {
    const bar = readFileSync(join(__dirname, "_DataminingAdminBar.tsx"), "utf8")
    expect(bar).toContain("<IndexMaintenance />")
    const page = readFileSync(join(__dirname, "DataminingPage.tsx"), "utf8")
    expect(page).toContain("{isAdmin && <DataminingAdminBar />}")
  })
  it("de und en haben dieselben Schlüssel und dieselben Platzhalter", () => {
    expect(keys(en)).toEqual(keys(de))
    const ph = (s: string) => [...s.matchAll(/\{\{(\w+)\}\}/g)].map((m) => m[1]).sort()
    for (const k of keys(de)) {
      expect(ph((en as Record<string, string>)[k]), k).toEqual(ph((de as Record<string, string>)[k]))
    }
    expect(en.sync).toBe("Catch up index")
    expect(de.sync).toBe("Index nachholen")
    expect(de.backfill).toBe("Volltext nachtragen")
  })
})
