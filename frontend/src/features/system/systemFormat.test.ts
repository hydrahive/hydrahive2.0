import { describe, expect, it } from "vitest"
import i18next from "i18next"
import de from "@/i18n/locales/de/system.json"
import en from "@/i18n/locales/en/system.json"
import { formatUptime } from "./systemFormat"

async function tFor(lng: "de" | "en") {
  const inst = i18next.createInstance()
  await inst.init({ lng, resources: { de: { system: de }, en: { system: en } }, defaultNS: "system",
    interpolation: { escapeValue: false } })
  return inst.t.bind(inst) as (key: string, options?: Record<string, unknown>) => string
}

describe("formatUptime", () => {
  // Handbuch-Screenshot 29.11.: Kopfzeile zeigte „läuft seit uptime.hours_minutes“ (Schlüssel fehlte).
  it("nutzt vorhandene Schlüssel – unter einem Tag Stunden und Minuten", async () => {
    const t = await tFor("de")
    expect(formatUptime(2 * 3600 + 5 * 60, t)).toBe("2h 5m")
  })
  it("ab einem Tag Tage und Stunden", async () => {
    const t = await tFor("en")
    expect(formatUptime(3 * 86400 + 4 * 3600 + 59, t)).toBe("3d 4h")
  })
})
