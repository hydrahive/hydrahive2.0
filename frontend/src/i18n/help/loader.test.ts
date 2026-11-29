import { describe, expect, it } from "vitest"
import { buildIndex, loadHelp, resolveImages } from "./loader"

const raw = (text: string) => () => Promise.resolve(text)

describe("Hilfe aus Kern und Modulen", () => {
  const core = {
    "./de/atelier.md": raw("# Atelier (Kern)"),
    "./de/buddy.md": raw("# Buddy"),
    "./en/buddy.md": raw("# Buddy EN"),
  }
  const modules = {
    "../../modules/atelier/help/de/atelier.md": raw("# Atelier (Modul)"),
    "../../modules/haushaltsbuch/help/de/haushaltsbuch.md": raw("# Haushaltsbuch"),
    "../../modules/evil/help/de/../../x.md": raw("böse"),
    "../../modules/x/help/deu/x.md": raw("falsche Sprache"),
  }

  it("findet Kern- und Modul-Artikel", () => {
    const { index } = buildIndex(core, modules)
    expect([...index.keys()].sort()).toEqual(["atelier", "buddy", "haushaltsbuch"])
  })

  it("das Modul gewinnt, wenn es dasselbe Thema mitbringt", async () => {
    const { index, origin } = buildIndex(core, modules)
    expect(await index.get("atelier")!.get("de")!()).toBe("# Atelier (Modul)")
    expect(origin.get("atelier")).toEqual({ source: "module", module: "atelier" })
    expect(origin.get("buddy")).toEqual({ source: "core", module: undefined })
  })

  it("ignoriert Pfade, die nicht dem Schema entsprechen", () => {
    const { index } = buildIndex(core, modules)
    expect(index.has("x")).toBe(false)
  })
})

describe("Modul-Hilfe liegt im Modul", () => {
  // Gegenprobe zum Umzug: Liegen alte Kopien wieder im Kern, wäre unklar, welcher Text gilt.
  const moved = ["archiver", "atelier", "blueprint", "boardgames", "cryptoboard", "deepresearch", "homeassistant",
    "mailbox", "minigames", "musicplayer", "notizbuch", "patientenakte", "scratchpad", "tasks", "videoeditor"]
  const coreFiles = Object.keys(import.meta.glob("./*/*.md"))

  it.each(moved)("kein Kern-Artikel mehr für %s", (topic) => {
    expect(coreFiles.filter((p) => p.endsWith(`/${topic}.md`))).toEqual([])
  })
})

describe("Bilder im Hilfe-Artikel (docs/specs/handbuch-screenshots.md, B3)", () => {
  const core = { "./de/bilder/start.webp": "/assets/start-abc.webp" }
  const mods = { "../../modules/haushaltsbuch/help/de/bilder/buchungen.png": "/assets/buchungen-def.png" }

  it("ersetzt den relativen Kern-Pfad durch die Asset-URL", () => {
    const md = "Text\n\n![Start](bilder/start.webp)\n"
    expect(resolveImages(md, { source: "core" }, "de", core)).toBe("Text\n\n![Start](/assets/start-abc.webp)\n")
  })

  it("ersetzt den relativen Modul-Pfad über das Modul-Verzeichnis", () => {
    const md = "![Buchungen](bilder/buchungen.png)"
    expect(resolveImages(md, { source: "module", module: "haushaltsbuch" }, "de", mods)).toBe("![Buchungen](/assets/buchungen-def.png)")
    // anderes Modul mit gleichem Dateinamen findet das Bild nicht
    expect(resolveImages(md, { source: "module", module: "tasks" }, "de", mods)).toBe("Buchungen")
  })

  it("fehlendes Bild und unzulässige Pfade → nur Alt-Text bzw. unverändert", () => {
    expect(resolveImages("![Weg](bilder/weg.webp)", { source: "core" }, "de", core)).toBe("Weg")
    expect(resolveImages("![x](bilder/../geheim.png)", { source: "core" }, "de", core)).toBe("![x](bilder/../geheim.png)")
    expect(resolveImages("![Extern](https://example.org/a.png)", { source: "core" }, "de", core)).toBe("![Extern](https://example.org/a.png)")
  })

  it("loadHelp liefert das Nachweis-Bild als echte URL statt bilder/…", async () => {
    const md = await loadHelp("helpdesk", "de")
    expect(md).toMatch(/!\[[^\]]+\]\([^)]*beispiel-leer[^)]*\.webp\)/)
    expect(md).not.toContain("](bilder/")
  })
})
