// Spec docs/specs/blender-addon.md: Das Ergebnis eines Blender-Laufs steht in der Abschlusszeile des gemeinsamen Logs.
import { describe, expect, it, vi } from "vitest"

vi.mock("@/shared/api-client", () => ({ api: { get: vi.fn(), post: vi.fn() } }))
import { blenderOutcome } from "./blenderApi"

const head = "[hh2-media] ===== 2026-11-30 22:00:00 Anfrage: blender-install =====\n"

describe("blenderOutcome", () => {
  it("erkennt Erfolg bei Installation und Entfernen", () => {
    expect(blenderOutcome([head, "[hh2-media] FERTIG: blender-install ok\n"])).toBe("ok")
    expect(blenderOutcome([head, "[hh2-media] FERTIG: blender-uninstall ok\n"])).toBe("ok")
  })
  it("erkennt einen Fehler", () => {
    expect(blenderOutcome([head, "[hh2-media] FEHLER: blender-install fehlgeschlagen — siehe oben.\n"])).toBe("failed")
  })
  it("läuft noch, solange nur die Kopfzeile da ist", () => {
    expect(blenderOutcome([head, "[hh2-blender] Blender 4.5.17 laden\n"])).toBeNull()
  })
  it("zählt nur den letzten Lauf, nicht frühere", () => {
    const alt = ["[hh2-media] ===== alt =====\n", "[hh2-media] FEHLER: blender-install fehlgeschlagen\n"]
    expect(blenderOutcome([...alt, head])).toBeNull()
    expect(blenderOutcome([...alt, head, "[hh2-media] FERTIG: blender-install ok\n"])).toBe("ok")
  })
  it("ein Local-Media-Erfolg zählt nicht als Blender-Erfolg", () => {
    expect(blenderOutcome([head, "[hh2-media] FERTIG: install ok\n"])).toBeNull()
  })
})
