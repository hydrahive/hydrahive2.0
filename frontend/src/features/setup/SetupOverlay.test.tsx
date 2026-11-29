// Erststart-Assistent E6: Ansicht der Schritte, Wiederverwendung von ProviderForm/OAuthFlow, lazy im Register,
// Auto-Öffnen auf der Startseite, Abschluss und Texte de + en (statisch gerendert, ohne DOM).
import { readFileSync } from "node:fs"
import { join } from "node:path"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"
import de from "@/i18n/locales/de/setup.json"
import en from "@/i18n/locales/en/setup.json"

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (k: string, o?: Record<string, unknown>) => (o ? `${k}:${JSON.stringify(o)}` : k) }),
}))
vi.mock("@/shared/api-client", () => ({ api: { get: vi.fn(), put: vi.fn(), post: vi.fn(), delete: vi.fn() } }))
vi.mock("@/i18n", () => ({ default: { hasResourceBundle: () => true, addResourceBundle: vi.fn() } }))
vi.mock("@/shared/colors", () => ({ rgbFor: () => "0 0 0" }))
import { OVERLAYS } from "@/features/overlays/registry"
import { finishSetup, skipSetup } from "./setupFlow"
import { autoOpenSearch } from "./useSetupAutoOpen"
import { SetupWizardBody, SetupWizardFooter, type WizardHandlers } from "./SetupWizardView"
import { INITIAL_WIZARD, type WizardState } from "./setupWizard"
import type { SetupStatus } from "./setupLogic"

const noop = () => {}
const h: WizardHandlers = { onPick: noop, onSaveProvider: noop, onOAuthConnected: noop, onModel: noop, onApplyModel: noop, onRetryTest: noop, onBack: noop, onFinish: noop, onSkip: noop }
const REC = { provider_id: "anthropic", model: "claude-opus-4-8", candidates: ["claude-opus-4-8", "claude-haiku-4-5"] }
const body = (s: Partial<WizardState>) => renderToStaticMarkup(<SetupWizardBody state={{ ...INITIAL_WIZARD, ...s }} config={null} h={h} />)
const footer = (s: Partial<WizardState>) => renderToStaticMarkup(<SetupWizardFooter state={{ ...INITIAL_WIZARD, ...s }} h={h} />)
const keys = (o: unknown, p = ""): string[] =>
  typeof o === "string" ? [p] : o && typeof o === "object" ? Object.entries(o).flatMap(([k, v]) => keys(v, p ? `${p}.${k}` : k)) : []

describe("SetupWizardView – die vier Schritte", () => {
  it("Schritt 1: Anbieterauswahl aus der vorhandenen Anbieterliste, Schrittanzeige 1 von 4", () => {
    const out = body({})
    expect(out).toContain('data-setup-step="provider"')
    expect(out).toContain('data-provider="anthropic"')
    expect(out).toContain('data-provider="openai-codex"')
    expect(out).toContain("step_of:{&quot;n&quot;:1,&quot;total&quot;:4}")
  })
  it("Schritt 2: nutzt die vorhandene ProviderForm (Anbieter fest), Anthropic mit OAuth-Login (OAuthFlow)", () => {
    const out = body({ step: "access", providerId: "anthropic" })
    expect(out).toContain('data-setup-step="access"')
    expect(out).toMatch(/<select[^>]*disabled/)           // ProviderForm im Bearbeiten-Modus: Anbieter fest
    expect(out).toContain('type="password"')              // Key-Feld aus ProviderForm
    expect(out).toContain("OAuth-Login")                  // OAuthFlow aus ProviderForm
  })
  it("Schritt 3: Empfehlung vorausgewählt und als empfohlen markiert, Auswahl änderbar", () => {
    const out = body({ step: "model", providerId: "anthropic", recommendation: REC, model: "claude-opus-4-8" })
    expect(out).toContain('data-setup-model-select="1"')
    expect(out).toMatch(/<option value="claude-opus-4-8" selected="">claude-opus-4-8 \(model.recommended\)<\/option>/)
    expect(out).toContain('<option value="claude-haiku-4-5">claude-haiku-4-5</option>')
  })
  it("Schritt 3 mit Stufen: Karten im Assistenten, Empfohlen gewählt (Details: ModelStep.test.tsx)", () => {
    const tiers = { recommended: "claude-sonnet-5", budget: "claude-haiku-4-5", strong: "claude-opus-5-5" }
    const out = body({ step: "model", providerId: "anthropic", model: "claude-sonnet-5",
      recommendation: { provider_id: "anthropic", model: "claude-sonnet-5", tiers, candidates: Object.values(tiers) } })
    expect(out).toContain('data-setup-tiers="1"')
    expect(out).toMatch(/<button[^>]*role="radio"[^>]*aria-checked="true"[^>]*data-setup-tier="recommended"/)
  })
  it("Schritt 3 ohne Empfehlung: Hinweis und freie Eingabe der Modell-ID", () => {
    const out = body({ step: "model", providerId: "ollama", recommendation: { provider_id: "ollama", model: null, candidates: [] } })
    expect(out).toContain('data-setup-no-model="1"')
    expect(out).toContain('data-setup-model-input="1"')
  })
  it("Schritt 4: Antwort des Modells sichtbar, Fertig aktiv", () => {
    const s = { step: "test" as const, model: "m1", test: { status: "ok" as const, response: "Hallo, ich bin bereit." } }
    expect(body(s)).toContain('data-setup-test="ok"')
    expect(body(s)).toContain("Hallo, ich bin bereit.")
    const finish = footer(s).match(/<button[^>]*data-setup-action="finish"[^>]*>/)![0]
    expect(finish).not.toContain('disabled=""')
  })
  it("Schritt 4 Fehler: verständliche Meldung als Alert, Erneut testen, Fertig gesperrt", () => {
    const s = { step: "test" as const, model: "m1", test: { status: "failed" as const, message: "LLM-Test fehlgeschlagen: invalid x-api-key" } }
    const out = body(s)
    expect(out).toMatch(/role="alert"[^>]*data-setup-test="failed"/)
    expect(out).toContain("LLM-Test fehlgeschlagen: invalid x-api-key")
    expect(out).toContain("test.failed_hint")
    expect(footer(s)).toContain('data-setup-action="retry"')
    expect(footer(s).match(/<button[^>]*data-setup-action="finish"[^>]*>/)![0]).toContain('disabled=""')
  })
  it("Fehler beim Speichern erscheint als Meldung im Schritt", () => {
    expect(body({ step: "access", providerId: "openai", error: "Ungültiger Schlüssel" })).toMatch(/role="alert" data-setup-error="1"[^>]*>Ungültiger Schlüssel/)
  })
})

describe("Überspringen (E7)", () => {
  it("Knopf „Überspringen“ in jedem Schritt bis zum erfolgreichen Test, Hinweis im ersten Schritt", () => {
    for (const step of ["provider", "access", "model", "test"] as const) {
      expect(footer({ step, providerId: "openai" }), step).toMatch(/<button[^>]*data-setup-action="skip"[^>]*>actions.skip<\/button>/)
    }
    expect(body({})).toContain('data-setup-skip-hint="1"')
    expect(footer({ step: "test", model: "m", test: { status: "ok", response: "hi" } })).not.toContain('data-setup-action="skip"')
  })
  it("Überspringen: PUT /api/setup/skip, Status übernehmen, dann Fenster zu", async () => {
    const order: string[] = []
    const skipped: SetupStatus = { llm_ready: false, reason: "llm_no_config", is_admin: true, skipped: true }
    await skipSetup(async () => { order.push("PUT skip"); return skipped }, (s) => order.push(`status skipped=${s.skipped}`), () => order.push("close"))
    expect(order).toEqual(["PUT skip", "status skipped=true", "close"])
  })
  it("Überspringen schlägt fehl: Fenster bleibt offen (Fehler geht an den Aufrufer)", async () => {
    const close = vi.fn()
    await expect(skipSetup(async () => { throw new Error("nur Admins") }, vi.fn(), close)).rejects.toThrow("nur Admins")
    expect(close).not.toHaveBeenCalled()
  })
  it("setupApi.skip schickt {skipped:true} an /setup/skip", async () => {
    const { api } = await import("@/shared/api-client")
    const { setupApi } = await import("./setupApi")
    await setupApi.skip()
    expect(api.put).toHaveBeenCalledWith("/setup/skip", { skipped: true })
  })
})

describe("Einbindung", () => {
  it("lazy im Overlay-Register als ?section=setup, nur Admin, Lader importiert SetupOverlay", () => {
    expect(OVERLAYS.setup.access).toBe("admin")
    const reg = readFileSync(join(__dirname, "../overlays/registry.ts"), "utf8")
    expect(reg).toContain('import("@/features/setup/SetupOverlay"), "SetupOverlay")')
  })
  it("Startseite importiert weder Register noch Fenster statisch (Start-Bundle bleibt frei)", () => {
    const page = readFileSync(join(__dirname, "../startdesk/StartDeskPage.tsx"), "utf8")
    const hook = readFileSync(join(__dirname, "useSetupAutoOpen.ts"), "utf8")
    for (const src of [page, hook]) {
      expect(src).not.toMatch(/from "@\/features\/overlays\/registry"|from "\.\/SetupOverlay"|SetupWizardView/)
    }
    expect(page).toContain("useSetupAutoOpen()")
  })
  it("Auto-Öffnen: Admin ohne Modell bekommt ?section=setup, sonst nichts; offenes Fenster bleibt", () => {
    const st = (o: Partial<SetupStatus>): SetupStatus => ({ llm_ready: false, reason: "llm_no_config", is_admin: true, skipped: false, ...o })
    expect(autoOpenSearch(st({}), false, "?q=1")).toBe("?q=1&section=setup")
    expect(autoOpenSearch(st({ is_admin: false }), false, "")).toBeNull()
    expect(autoOpenSearch(st({ skipped: true }), false, "")).toBeNull()
    expect(autoOpenSearch(st({ llm_ready: true, reason: null }), false, "")).toBeNull()
    expect(autoOpenSearch(st({}), true, "")).toBeNull()
    expect(autoOpenSearch(st({}), false, "?section=llm")).toBeNull()
  })
  it("Abschluss: erst Status neu laden, dann Fenster zu", async () => {
    const order: string[] = []
    await finishSetup(async () => { order.push("status") }, () => order.push("close"))
    expect(order).toEqual(["status", "close"])
  })
})

describe("Texte de + en", () => {
  it("gleiche Schlüssel in beiden Sprachen, keine leeren Texte", () => {
    expect(keys(en).sort()).toEqual(keys(de).sort())
    for (const k of keys(de)) expect(k.split(".").reduce<unknown>((o, p) => (o as Record<string, unknown>)[p], de), k).not.toBe("")
  })
  it("Titel „Erste Einrichtung“ / „First-time setup“, Nicht-Admin-Text wie im Zieldokument", () => {
    expect([de.title, en.title]).toEqual(["Erste Einrichtung", "First-time setup"])
    expect(de.notice.user).toBe("Ein Admin muss zuerst ein Sprachmodell einrichten.")
  })
  it("setup.json steht nicht in den Start-Locales (kommt lazy mit dem Fenster)", () => {
    for (const f of ["locales-de.ts", "locales-en.ts"]) {
      expect(readFileSync(join(__dirname, "../../i18n", f), "utf8"), f).not.toMatch(/setup\.json/)
    }
  })
})
