import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { gzipSync } from "node:zlib"
import { describe, expect, it } from "vitest"
import { BUDGET_GZIP_BYTES, measure, startChunks } from "./check-bundle-budget.mjs"

const HTML = `<!doctype html><html><head>
<script type="module" crossorigin src="/assets/index-A.js"></script>
<link rel="modulepreload" crossorigin href="/assets/vendor-react-B.js">
<link rel="stylesheet" crossorigin href="/assets/index-C.css">
<link rel="icon" href="/favicon.svg">
<link rel="modulepreload" href="/assets/vendor-react-B.js">
<script src="https://cdn.example.org/fremd.js"></script>
</head><body><script>console.log("inline")</script></body></html>`

describe("check-bundle-budget", () => {
  it("zählt script src und modulepreload, aber kein CSS, Icon, Inline- oder Fremdskript", () => {
    expect(startChunks(HTML)).toEqual(["/assets/index-A.js", "/assets/vendor-react-B.js"])
  })

  it("summiert die gzip-Größen der Start-Chunks", () => {
    const dist = mkdtempSync(join(tmpdir(), "hh-budget-"))
    mkdirSync(join(dist, "assets"))
    writeFileSync(join(dist, "index.html"), HTML)
    const a = Buffer.from("export const a = 1;\n".repeat(200))
    const b = Buffer.from("export const b = 'react';\n".repeat(50))
    writeFileSync(join(dist, "assets/index-A.js"), a)
    writeFileSync(join(dist, "assets/vendor-react-B.js"), b)
    writeFileSync(join(dist, "assets/lazy-D.js"), Buffer.alloc(100_000, 1))
    const m = measure(dist)
    expect(m.rows).toHaveLength(2)
    expect(m.raw).toBe(a.length + b.length)
    expect(m.gz).toBe(gzipSync(a, { level: 9 }).length + gzipSync(b, { level: 9 }).length)
  })

  it("Budget liegt beim Messwert aus Etappe B (202.401 Byte) plus kleinem Puffer, unter dem Ziel 0,8 MB", () => {
    expect(BUDGET_GZIP_BYTES).toBeGreaterThanOrEqual(202_401)
    expect(BUDGET_GZIP_BYTES).toBeLessThanOrEqual(210_000)
    expect(BUDGET_GZIP_BYTES).toBeLessThanOrEqual(800_000)
  })
})
