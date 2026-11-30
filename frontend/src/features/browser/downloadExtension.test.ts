import { describe, expect, it, vi } from "vitest"

vi.mock("@/shared/api-client", () => ({
  buildErrorMessage: (body: { detail?: { code?: string } }, status: number) => body.detail?.code ? `fehler:${body.detail.code}` : `HTTP ${status}`,
}))
vi.mock("@/features/auth/useAuthStore", () => ({ useAuthStore: { getState: () => ({ token: "TOKEN" }) } }))

import { downloadExtension, filenameFrom } from "./downloadExtension"

const zipResponse = (headers: Record<string, string> = {}) =>
  new Response(new Blob(["PK"]), { status: 200, headers: { "content-disposition": 'attachment; filename="hydrahive-browser-extension-0.1.0.zip"', ...headers } })

describe("filenameFrom", () => {
  it("liest den Dateinamen mit Version", () => {
    expect(filenameFrom('attachment; filename="hydrahive-browser-extension-0.1.0.zip"')).toBe("hydrahive-browser-extension-0.1.0.zip")
  })
  it("nimmt bei fehlendem oder ungewöhnlichem Header den Ersatznamen", () => {
    expect(filenameFrom(null)).toBe("hydrahive-browser-extension.zip")
    expect(filenameFrom('attachment; filename="../../etc/passwd"')).toBe("hydrahive-browser-extension.zip")
    expect(filenameFrom('attachment; filename="x.exe"')).toBe("hydrahive-browser-extension.zip")
  })
})

describe("downloadExtension", () => {
  it("fragt mit Anmelde-Token ab und liefert Name und Datei", async () => {
    const fetchImpl = vi.fn(async () => zipResponse())
    const out = await downloadExtension(fetchImpl as unknown as typeof fetch)
    expect(fetchImpl).toHaveBeenCalledWith("/api/browser/extension.zip", { headers: { Authorization: "Bearer TOKEN" } })
    expect(out.filename).toBe("hydrahive-browser-extension-0.1.0.zip")
    expect(out.blob.size).toBeGreaterThan(0)
  })

  it("Serverfehler wird als sichtbare Meldung geworfen, nicht verschluckt", async () => {
    const fetchImpl = vi.fn(async () => new Response(JSON.stringify({ detail: { code: "browser_extension_missing" } }), { status: 503 }))
    await expect(downloadExtension(fetchImpl as unknown as typeof fetch)).rejects.toThrow("fehler:browser_extension_missing")
  })

  it("Fehler ohne lesbaren Body wird zu „HTTP <Status>“", async () => {
    const fetchImpl = vi.fn(async () => new Response("kaputt", { status: 502 }))
    await expect(downloadExtension(fetchImpl as unknown as typeof fetch)).rejects.toThrow("HTTP 502")
  })

  it("Netzfehler wird nicht verschluckt", async () => {
    const fetchImpl = vi.fn(async () => { throw new TypeError("Failed to fetch") })
    await expect(downloadExtension(fetchImpl as unknown as typeof fetch)).rejects.toThrow("Failed to fetch")
  })
})
