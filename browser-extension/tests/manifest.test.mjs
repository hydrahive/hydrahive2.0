import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const m = JSON.parse(readFileSync(new URL("../manifest.json", import.meta.url), "utf8"));

test("Manifest V3, Name, Berechtigungen", () => {
  assert.equal(m.manifest_version, 3);
  assert.equal(m.name, "HydraHive");
  assert.deepEqual(m.permissions, ["storage"]);
});

test("keine festen host_permissions, nur optionale", () => {
  assert.equal(m.host_permissions, undefined);
  assert.deepEqual(m.optional_host_permissions, ["https://*/*", "http://*/*"]);
});

test("Popup und Optionen", () => {
  assert.equal(m.action.default_popup, "popup.html");
  assert.equal(m.options_ui.page, "options.html");
});

test("Erweiterungs-ID-Feld ist Base64 eines öffentlichen RSA-Schlüssels (SPKI)", () => {
  const k = m["key"];
  assert.match(k, /^[A-Za-z0-9+/]+=*$/);
  const der = Buffer.from(k, "base64");
  assert.equal(der[0], 0x30); // DER SEQUENCE
  assert.ok(der.length > 250);
});
