import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (k: string, o?: Record<string, string>) => (o ? `${k}:${JSON.stringify(o)}` : k) }),
}))
vi.mock("./downloadExtension", () => ({ downloadExtension: vi.fn(), saveBlob: vi.fn() }))
vi.mock("./api", () => ({ browserApi: { createCode: vi.fn(), listKeys: vi.fn(async () => []), removeKey: vi.fn() } }))

import { BrowserKeyList } from "./BrowserKeyList"
import { BrowserPairingSection } from "./BrowserPairingSection"
import { PairingCodeBox } from "./PairingCodeBox"

const noop = () => {}

describe("BrowserPairingSection", () => {
  it("zeigt Titel, Hinweis und den Knopf zum Erzeugen", () => {
    const html = renderToStaticMarkup(<BrowserPairingSection />)
    expect(html).toContain("browser.title")
    expect(html).toContain("browser.subtitle")
    expect(html).toContain("browser.create")
  })

  it("zeigt am Anfang keinen Code", () => {
    const html = renderToStaticMarkup(<BrowserPairingSection />)
    expect(html).not.toContain("browser.code_once")
  })
})

describe("BrowserKeyList", () => {
  it("zeigt bei leerer Liste den Hinweis", () => {
    expect(renderToStaticMarkup(<BrowserKeyList keys={[]} onRemove={noop} />)).toContain("browser.empty")
  })

  it("zeigt Name, Kopplungsdatum und zuletzt gesehen, aber keinen Schlüssel", () => {
    const html = renderToStaticMarkup(
      <BrowserKeyList
        keys={[{ key_id: "0123456789abcdef", device_name: "Chrome auf Arbeitsrechner", created_at: "2026-11-29T20:00:00Z", last_seen_at: "2026-11-29T21:00:00Z" }]}
        onRemove={noop}
      />,
    )
    expect(html).toContain("Chrome auf Arbeitsrechner")
    expect(html).toContain("browser.paired_on")
    expect(html).toContain("browser.last_seen")
    expect(html).toContain("browser.remove")
    expect(html).not.toContain("hhb_")
  })

  it("zeigt „noch nie gesehen“, wenn der Browser noch nie abgefragt hat", () => {
    const html = renderToStaticMarkup(
      <BrowserKeyList keys={[{ key_id: "0123456789abcdef", device_name: "X", created_at: "2026-11-29T20:00:00Z", last_seen_at: null }]} onRemove={noop} />,
    )
    expect(html).toContain("browser.never_seen")
    expect(html).not.toContain("browser.last_seen")
  })
})

describe("PairingCodeBox", () => {
  it("zeigt den Code mit Ablaufzeit und den Hinweis, dass er nur einmal erscheint", () => {
    const html = renderToStaticMarkup(
      <PairingCodeBox code={{ code: "GEHEIMER-CODE-123", expires_at: "2026-11-29T22:00:00Z" }} copied={false} onCopy={noop} onDismiss={noop} />,
    )
    expect(html).toContain("GEHEIMER-CODE-123")
    expect(html).toContain("browser.code_once")
    expect(html).toContain("browser.dismiss")
  })
})

import { BrowserKeysView } from "./BrowserKeysView"

describe("BrowserKeysView", () => {
  it("Ladefehler zeigt Fehler und „erneut laden“, nie „noch kein Browser gekoppelt“", () => {
    const html = renderToStaticMarkup(<BrowserKeysView load="error" keys={[]} onRemove={noop} onRetry={noop} />)
    expect(html).toContain("browser.load_failed")
    expect(html).toContain("browser.retry")
    expect(html).not.toContain("browser.empty")
  })

  it("leere Liste nach erfolgreichem Laden zeigt den Hinweis", () => {
    const html = renderToStaticMarkup(<BrowserKeysView load="ok" keys={[]} onRemove={noop} onRetry={noop} />)
    expect(html).toContain("browser.empty")
    expect(html).not.toContain("browser.load_failed")
  })

  it("während des Ladens weder Liste noch Fehler", () => {
    const html = renderToStaticMarkup(<BrowserKeysView load="loading" keys={[]} onRemove={noop} onRetry={noop} />)
    expect(html).toContain("browser.loading")
    expect(html).not.toContain("browser.empty")
  })
})

import { ExtensionDownload } from "./ExtensionDownload"

describe("ExtensionDownload", () => {
  it("zeigt Knopf und die drei Schritte der Anleitung", () => {
    const html = renderToStaticMarkup(<ExtensionDownload busy={false} onDownload={noop} />)
    expect(html).toContain("browser.download")
    for (const n of [1, 2, 3]) expect(html).toContain(`browser.download_step${n}`)
    expect(html).not.toMatch(/\sdisabled(=|\s|>)/) // echtes Attribut, nicht die CSS-Klasse „disabled:…“
  })

  it("sperrt den Knopf, solange vorbereitet wird", () => {
    const html = renderToStaticMarkup(<ExtensionDownload busy onDownload={noop} />)
    expect(html).toContain("browser.download_busy")
    expect(html).toMatch(/\sdisabled(=|\s|>)/)
  })

  it("steht im Profil-Abschnitt", () => {
    expect(renderToStaticMarkup(<BrowserPairingSection />)).toContain("browser.download_step1")
  })
})
