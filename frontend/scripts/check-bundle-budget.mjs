#!/usr/bin/env node
// Start-Bundle-Budget (Review 29.11.2026, Welle 1, Etappe A4).
//
// Misst die JavaScript-Menge, die der Browser beim ersten Aufruf lädt: alle
// Dateien, die dist/index.html per <script src> oder <link rel="modulepreload">
// einbindet. Je Datei zählt die gzip-Größe (zlib Stufe 9 wie `gzip -9`), die
// Summe darf BUDGET_GZIP_BYTES nicht überschreiten. CSS zählt nicht mit.
//
// Aufruf nach `vite build`:  node scripts/check-bundle-budget.mjs [dist-Ordner]
// Exit 1, wenn das Budget gerissen ist oder index.html keine Skripte nennt.
import { appendFileSync, existsSync, readFileSync } from "node:fs"
import { join, resolve } from "node:path"
import { pathToFileURL } from "node:url"
import { gzipSync } from "node:zlib"

// Verlauf:
// - Etappe A4 (core@dd232189): 1.577.746 Byte gzip, Budget 1.612.000.
// - Etappe B (PR #826, 29.11.2026): Seiten lazy, manualChunks auf Paketgrenzen,
//   Icons über lucide-react/dynamic, Englisch lazy, Markdown/@xyflow aus dem
//   Startpfad. Gemessen 202.401 Byte gzip, Budget = Messwert + ≈ 2 % (206.500).
// Ändern nur bewusst und mit Begründung im PR. Wachsen darf das Start-Bundle nicht.
export const BUDGET_GZIP_BYTES = 206_500

const fmt = (n) => `${(n / 1000).toFixed(1).padStart(8)} kB`

/** URLs aller JS-Dateien, die index.html beim Start lädt (Reihenfolge wie im HTML). */
export function startChunks(html) {
  const found = []
  for (const [tag, name] of html.matchAll(/<(script|link)\b[^>]*>/gi)) {
    let url = null
    if (name.toLowerCase() === "script") {
      url = /\bsrc\s*=\s*["']([^"']+)["']/i.exec(tag)?.[1] ?? null
    } else if (/\brel\s*=\s*["']modulepreload["']/i.test(tag)) {
      url = /\bhref\s*=\s*["']([^"']+)["']/i.exec(tag)?.[1] ?? null
    }
    if (url && /\.m?js(\?|$)/.test(url) && !/^(https?:)?\/\//.test(url) && !found.includes(url)) {
      found.push(url)
    }
  }
  return found
}

export function measure(dist) {
  const indexPath = join(dist, "index.html")
  const chunks = startChunks(readFileSync(indexPath, "utf8"))
  const rows = chunks.map((url) => {
    const data = readFileSync(join(dist, url.replace(/^\//, "").split("?")[0]))
    return { url, raw: data.length, gz: gzipSync(data, { level: 9 }).length }
  })
  return {
    rows,
    raw: rows.reduce((s, r) => s + r.raw, 0),
    gz: rows.reduce((s, r) => s + r.gz, 0),
  }
}

function main() {
  const dist = resolve(process.argv[2] || "dist")
  if (!existsSync(join(dist, "index.html"))) {
    console.error(`[bundle-budget] ${join(dist, "index.html")} fehlt – erst \`vite build\` ausführen.`)
    return 1
  }
  const { rows, raw, gz } = measure(dist)
  if (rows.length === 0) {
    console.error("[bundle-budget] index.html lädt keine JS-Datei – Messung unmöglich.")
    return 1
  }
  console.log(`[bundle-budget] ${rows.length} Start-Chunks (script src + modulepreload):`)
  for (const r of [...rows].sort((a, b) => b.gz - a.gz)) {
    console.log(`  ${fmt(r.gz)} gzip  ${fmt(r.raw)} roh  ${r.url}`)
  }
  console.log(`[bundle-budget] Summe:  ${fmt(gz)} gzip (${gz} Byte), ${fmt(raw)} roh`)
  console.log(`[bundle-budget] Budget: ${fmt(BUDGET_GZIP_BYTES)} gzip (${BUDGET_GZIP_BYTES} Byte)`)
  if (process.env.GITHUB_STEP_SUMMARY) {
    // Messwert auch in der Job-Übersicht, ohne das Log zu öffnen.
    const line = `Start-Bundle: **${(gz / 1000).toFixed(1)} kB gzip** (${(raw / 1000).toFixed(1)} kB roh, ${rows.length} Chunks), Budget ${(BUDGET_GZIP_BYTES / 1000).toFixed(1)} kB\n`
    try { appendFileSync(process.env.GITHUB_STEP_SUMMARY, line) } catch { /* nur Beiwerk */ }
  }
  if (gz > BUDGET_GZIP_BYTES) {
    console.error(
      `[bundle-budget] ROT: Start-Bundle ${gz - BUDGET_GZIP_BYTES} Byte über dem Budget. ` +
        "Neue Seiten/Bibliotheken per lazy() nachladen statt in den Start-Pfad ziehen.",
    )
    return 1
  }
  console.log(`[bundle-budget] OK, ${BUDGET_GZIP_BYTES - gz} Byte Luft.`)
  return 0
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) process.exit(main())
