// Test OHNE Mock für den Icon-Resolver (Review 29.11.2026, Etappe B2).
//
// moduleIcon() lädt lucide-Icons seit Etappe B lazy statt über `import * as Icons`.
// Dieser Test stellt sicher, dass dabei kein Icon verloren geht:
//
// 1. Für JEDEN Export von lucide-react, den der alte Resolver per `Icons[name]`
//    gefunden hätte, liefert loadModuleIcon(name) genau dieselbe Komponente.
//    Damit ist jeder Name abgedeckt, den ein Modul überhaupt nutzen kann.
// 2. Ist HH_MODULES_DIR gesetzt (Kern-CI-Job „Module Frontend“ setzt es auf den
//    Checkout von hydrahive2-modules@main), werden zusätzlich die tatsächlich von
//    Modulen genutzten Namen gesammelt und einzeln geprüft: `icon` in jeder
//    manifest.json sowie `icon: "…"` und `moduleIcon("…")` im Modul-Frontend-Code
//    (u. a. blueprint/palette-data.ts, homeassistant/entityControl.ts, nav in
//    index.tsx). Die blueprint-Tests mocken @/shared/module-icon, daher gehört
//    diese Prüfung in den Kern.
//
// 3. Manifest-Icons müssen echte lucide-Exporte sein; der historische Fallback
//    auf Boxes ist hier kein gültiges Ergebnis.
//
// Hier wird absichtlich das ganze lucide-react importiert – nur im Test, nicht im
// Bundle.
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs"
import { join } from "node:path"
import * as Icons from "lucide-react"
import { createElement, type ComponentType } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it } from "vitest"
import { loadModuleIcon, moduleIcon } from "./module-icon"

type AnyIcon = unknown
const OLD = Icons as unknown as Record<string, AnyIcon>

/** Was der alte Resolver als Icon zurückgegeben hätte (undefined → Boxes-Fallback). */
function oldResolve(name: string): AnyIcon | undefined {
  const v = Object.hasOwn(OLD, name) ? OLD[name] : undefined
  const isIcon = typeof v === "object" && v !== null && "$$typeof" in v && name !== "Icon"
  return isIcon ? v : undefined
}

const iconExports = Object.keys(OLD).filter((n) => oldResolve(n) !== undefined)

/**
 * Vergleich über das gerenderte SVG statt Objektidentität: vitest lädt
 * `lucide-react` (CJS-Einstieg) und `lucide-react/dynamic` (ESM-Icons) als
 * getrennte Module, im Browser-Build ist es dieselbe Datei. Gleiches SVG =
 * gleiches Icon.
 */
const svg = (icon: AnyIcon | null | undefined) =>
  icon ? renderToStaticMarkup(createElement(icon as ComponentType)) : null

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    if (e === "node_modules" || e.startsWith(".")) continue
    const p = join(dir, e)
    if (statSync(p).isDirectory()) walk(p, out)
    else if (/\.tsx?$/.test(e) && !/\.test\.tsx?$/.test(e)) out.push(p)
  }
  return out
}

function* moduleManifests(modsDir: string) {
  // Modul-Manifeste liegen direkt unter <modul>/, nicht in eingebetteten Paketen.
  for (const mod of readdirSync(modsDir).sort()) {
    const path = join(modsDir, mod, "manifest.json")
    if (existsSync(path)) {
      yield {
        location: `${mod}/manifest.json`,
        manifest: JSON.parse(readFileSync(path, "utf8")) as { icon?: unknown },
      }
    }
  }
}

/** Von Modulen genutzte Iconnamen → Fundstellen. */
export function collectModuleIconNames(modsDir: string): Map<string, string[]> {
  const names = new Map<string, string[]>()
  const add = (n: string, where: string) => names.set(n, [...(names.get(n) ?? []), where])
  for (const { location, manifest: { icon } } of moduleManifests(modsDir)) {
    if (typeof icon === "string" && icon) add(icon, location)
  }
  for (const mod of readdirSync(modsDir).sort()) {
    const root = join(modsDir, mod)
    if (!statSync(root).isDirectory()) continue
    const fe = join(root, "frontend")
    if (!existsSync(fe)) continue
    for (const file of walk(fe)) {
      const src = readFileSync(file, "utf8")
      const rel = file.slice(modsDir.length + 1)
      for (const m of src.matchAll(/\bicon\s*:\s*["']([A-Z][A-Za-z0-9]*)["']/g)) add(m[1], rel)
      for (const m of src.matchAll(/\bmoduleIcon\(\s*["']([A-Z][A-Za-z0-9]*)["']/g)) add(m[1], rel)
    }
  }
  return names
}

describe("moduleIcon-Resolver (ohne Mock)", () => {
  it("löst jeden lucide-Export genauso auf wie der alte `import * as Icons`-Resolver", async () => {
    expect(iconExports.length).toBeGreaterThan(1900)
    const lost: string[] = []
    for (const name of iconExports) {
      if (svg(await loadModuleIcon(name)) !== svg(oldResolve(name))) lost.push(name)
    }
    expect(lost).toEqual([])
  }, 120_000)

  it("unbekannte Namen fallen wie bisher auf Boxes zurück", async () => {
    expect(await loadModuleIcon("GibtEsNicht123")).toBeNull()
    expect(moduleIcon("")).toBe(Icons.Boxes)
    expect(moduleIcon("Layout")).toBe(moduleIcon("Layout")) // stabile Komponente je Name
  })

  const modsDir = process.env.HH_MODULES_DIR
  it.runIf(Boolean(modsDir))("akzeptiert in Modul-Manifesten nur echte lucide-react-Icon-Exporte", () => {
    const manifests = [...moduleManifests(modsDir!)]
    expect(manifests.length, "Keine Modul-Manifeste gefunden / no module manifests found").toBeGreaterThan(0)
    const invalid: string[] = []
    for (const { location, manifest } of manifests) {
      if (!Object.hasOwn(manifest, "icon")) continue // Kern-Default: Boxes
      const { icon } = manifest
      if (typeof icon !== "string" || oldResolve(icon) === undefined) {
        invalid.push(`${location}: ${JSON.stringify(icon)}`)
      }
    }
    expect(invalid, "Ungültige Manifest-Icons / invalid manifest icons").toEqual([])
    console.log(`[module-icons] ${manifests.length} Modul-Manifeste geprüft`)
  })

  it.runIf(Boolean(modsDir))("löst alle von Modulen genutzten Namen auf (HH_MODULES_DIR)", async () => {
    expect(existsSync(modsDir!)).toBe(true)
    const names = collectModuleIconNames(modsDir!)
    expect(names.size).toBeGreaterThan(30)
    const lost: string[] = []
    const unknownToLucide: string[] = []
    for (const [name, where] of names) {
      const before = oldResolve(name)
      const now = await loadModuleIcon(name)
      if (svg(now) !== svg(before)) lost.push(`${name} (${where.join(", ")})`)
      if (before === undefined) unknownToLucide.push(`${name} (${where.join(", ")})`)
    }
    console.log(`[module-icons] ${names.size} Namen aus ${modsDir} geprüft, verloren: ${lost.length}`)
    // Namen, die lucide gar nicht kennt, fielen schon vorher still auf Boxes zurück.
    // Kein Resolver-Verlust. Für Manifeste prüft der separate Export-Test strikt.
    if (unknownToLucide.length) console.warn(`[module-icons] lucide kennt nicht: ${unknownToLucide.join("; ")}`)
    expect(lost).toEqual([])
  }, 60_000)
})
