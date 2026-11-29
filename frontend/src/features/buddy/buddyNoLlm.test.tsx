// Erststart E7: Buddy ohne Sprachmodell (409 llm_not_configured) – Hinweis statt Seitenfehler, Admin mit Link.
import { readFileSync } from "node:fs"
import { join } from "node:path"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("@/i18n", () => ({ default: { hasResourceBundle: () => true, addResourceBundle: vi.fn() } }))
import { BuddyNoLlm, SETUP_LINK } from "@/features/setup/BuddyNoLlm"
import { buddyLoadError } from "./buddyNoLlm"

const coded = (code: string, msg = "x") => Object.assign(new Error(msg), { status: 409, code })

describe("buddyLoadError", () => {
  it("409 llm_not_configured → Hinweis statt Fehler", () => {
    expect(buddyLoadError(coded("llm_not_configured", "Ein Admin muss zuerst ein Sprachmodell einrichten."))).toEqual({ noLlm: true })
  })
  it("andere Fehler bleiben sichtbare Meldungen", () => {
    expect(buddyLoadError(coded("buddy_not_found", "Buddy fehlt"))).toEqual({ noLlm: false, message: "Buddy fehlt" })
    expect(buddyLoadError("kaputt")).toEqual({ noLlm: false, message: "Fehler" })
  })
})

describe("BuddyNoLlm", () => {
  it("Admin: Hinweis mit Knopf zur Einrichtung", () => {
    const h = renderToStaticMarkup(<BuddyNoLlm isAdmin onSetup={() => {}} />)
    expect(h).toContain('data-buddy-no-llm="admin"')
    expect(h).toContain("buddy.unavailable")
    expect(h).toContain("buddy.admin_hint")
    expect(h).toMatch(/<button[^>]*data-setup-open="1"[^>]*>actions.setup_now<\/button>/)
    expect(SETUP_LINK).toBe("/start?section=setup")
  })
  it("Nicht-Admin: nur der Hinweis, kein Knopf", () => {
    const h = renderToStaticMarkup(<BuddyNoLlm isAdmin={false} onSetup={() => {}} />)
    expect(h).toContain('data-buddy-no-llm="user"')
    expect(h).toContain("buddy.user_hint")
    expect(h).not.toContain("data-setup-open")
  })
  it("BuddyPage fängt 409 bei state() und clear() ab und zeigt BuddyNoLlm vor dem Fehlerzustand", () => {
    const src = readFileSync(join(__dirname, "BuddyPage.tsx"), "utf8")
    expect(src.match(/buddyLoadError\(e\)/g)).toHaveLength(2)
    expect(src.indexOf("if (noLlm) return <BuddyNoLlm")).toBeGreaterThan(-1)
    expect(src.indexOf("if (noLlm) return <BuddyNoLlm")).toBeLessThan(src.indexOf("if (error) return <BuddyLoading"))
  })
})
