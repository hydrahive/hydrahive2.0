// Review-Welle 2, E9: keine doppelte Kachel „Tokens heute“ in der oberen Reihe – der Token-Audit behält „Heute Tokens“.
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"
import deDash from "@/i18n/locales/de/dashboard.json"
import enDash from "@/i18n/locales/en/dashboard.json"

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
import { StatsRow } from "./_StatsRow"
import type { DashboardStats } from "./api"

const stats = { active_sessions: 3, tokens_today: 123456, tool_calls_today: 42, servers_running: 1, servers_total: 2 } as DashboardStats
const html = () => renderToStaticMarkup(<StatsRow stats={stats} />)

describe("Dashboard: obere Kachelreihe", () => {
  it("zeigt Sessions, Tool-Calls und Server – aber keine Kachel „Tokens heute“", () => {
    const out = html()
    for (const k of ["stats.active_sessions", "stats.tool_calls_today", "stats.servers_running"]) expect(out).toContain(k)
    expect(out).not.toContain("tokens_today")
    expect(out).not.toContain("123.5k")
  })
  it("Locale-Key stats.tokens_today ist weg, token_audit.tokens_today bleibt (de/en)", () => {
    for (const d of [deDash, enDash]) {
      expect("tokens_today" in d.stats).toBe(false)
      expect(d.token_audit.tokens_today).toBeTruthy()
    }
  })
})
