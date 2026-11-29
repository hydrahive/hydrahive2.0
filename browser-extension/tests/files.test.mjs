import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";

const path = (p) => new URL(`../${p}`, import.meta.url);
const manifest = JSON.parse(readFileSync(path("manifest.json"), "utf8"));

test("Manifest verweist nur auf vorhandene Dateien", () => {
  assert.ok(existsSync(path(manifest.action.default_popup)));
  assert.ok(existsSync(path(manifest.options_ui.page)));
});

test("Seiten binden vorhandene Skripte und Styles ein", () => {
  for (const page of ["popup.html", "options.html"]) {
    const html = readFileSync(path(page), "utf8");
    const refs = [...html.matchAll(/(?:src|href)="([^"#]+)"/g)].map((m) => m[1]);
    assert.ok(refs.length >= 2, page);
    for (const ref of refs) assert.ok(existsSync(path(ref)), `${page} → ${ref}`);
    assert.ok(!/<script(?![^>]*\bsrc=)/.test(html), `${page}: kein Inline-Skript (MV3-CSP)`);
  }
});

test("Oberflächen-Code setzt nie innerHTML und loggt nie", () => {
  for (const f of ["popup.js", "options.js", "src/dom.js", "src/api.js", "src/status.js"]) {
    const code = readFileSync(path(f), "utf8").split("\n").filter((l) => !l.trim().startsWith("//")).join("\n");
    assert.ok(!/innerHTML|outerHTML|insertAdjacentHTML/.test(code), `${f}: HTML-Einschleusung`);
    assert.ok(!/console\./.test(code), `${f}: console`);
  }
});

test("hidden-Attribut wird nicht durch display überschrieben (Koppel-Formular blendet sich aus)", () => {
  const css = readFileSync(path("styles.css"), "utf8");
  assert.match(css, /\[hidden\]\s*\{\s*display:\s*none\s*!important/);
});
