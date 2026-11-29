import { describe, expect, it } from "vitest"
import { initialPairingState, pairingReducer, type PairingState } from "./pairingState"

const key = (id: string) => ({ key_id: id, device_name: `Browser ${id}`, created_at: "2026-11-29T20:00:00Z", last_seen_at: null })
const code = (expires_at = "2026-11-29T22:00:00Z") => ({ code: "GEHEIMER-CODE", expires_at })
const loaded = (keys = [key("a")]): PairingState => pairingReducer(initialPairingState, { type: "loaded", keys })

describe("pairingReducer", () => {
  it("Code erscheint nach dem Erzeugen und verschwindet nach dem Schließen", () => {
    const shown = pairingReducer(loaded(), { type: "codeCreated", code: code() })
    expect(shown.code?.code).toBe("GEHEIMER-CODE")
    const closed = pairingReducer(shown, { type: "codeDismissed" })
    expect(closed.code).toBeNull()
    expect(JSON.stringify(closed)).not.toContain("GEHEIMER-CODE")
  })

  it("Entfernen fragt vorher nach: erst askRemove setzt das Ziel, Abbrechen nimmt es zurück", () => {
    const k = key("a")
    const asked = pairingReducer(loaded([k]), { type: "askRemove", key: k })
    expect(asked.removeTarget).toEqual(k)
    expect(asked.keys).toEqual([k]) // noch nichts gelöscht
    expect(pairingReducer(asked, { type: "cancelRemove" }).removeTarget).toBeNull()
  })

  it("Kopplung gelungen: neuer Browser in der Liste blendet den Code aus", () => {
    const shown = pairingReducer(loaded([key("a")]), { type: "codeCreated", code: code() })
    const after = pairingReducer(shown, { type: "loaded", keys: [key("a"), key("b")] })
    expect(after.code).toBeNull()
    expect(after.keys).toHaveLength(2)
  })

  it("gleiche Liste lässt den Code stehen", () => {
    const shown = pairingReducer(loaded([key("a")]), { type: "codeCreated", code: code() })
    expect(pairingReducer(shown, { type: "loaded", keys: [key("a")] }).code).not.toBeNull()
  })

  it("abgelaufener Code wird ausgeblendet, ein gültiger bleibt", () => {
    const shown = pairingReducer(loaded(), { type: "codeCreated", code: code("2026-11-29T22:00:00Z") })
    expect(pairingReducer(shown, { type: "tick", now: Date.parse("2026-11-29T21:59:59Z") }).code).not.toBeNull()
    expect(pairingReducer(shown, { type: "tick", now: Date.parse("2026-11-29T22:00:01Z") }).code).toBeNull()
  })

  it("Ladefehler ist ein eigener Zustand, nicht „leere Liste“", () => {
    const failed = pairingReducer(initialPairingState, { type: "loadFailed" })
    expect(failed.load).toBe("error")
    expect(failed.load).not.toBe("ok")
  })
})

describe("pairingReducer: Erneut laden", () => {
  it("setzt den Zustand von Fehler auf „lädt“, nicht auf „ok“", () => {
    const failed = pairingReducer(initialPairingState, { type: "loadFailed" })
    expect(pairingReducer(failed, { type: "reload" }).load).toBe("loading")
  })
})
