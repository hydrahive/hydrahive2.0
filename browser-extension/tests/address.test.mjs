import { test } from "node:test";
import assert from "node:assert/strict";
import { normalize } from "../src/address.js";

test("trimmt, kleinschreibt, schneidet Pfad/Query ab", () => {
  assert.deepEqual(normalize("  HTTPS://Beispiel.Local:8443/pfad?x=1 "), {
    ok: true, origin: "https://beispiel.local:8443", insecure: false,
  });
});

test("ergänzt https:// bei fehlendem Schema", () => {
  assert.deepEqual(normalize("meinserver.ts.net"), {
    ok: true, origin: "https://meinserver.ts.net", insecure: false,
  });
});

test("Fragment und Standardport werden abgeschnitten", () => {
  const r = normalize("https://a.de:443/x#frag");
  assert.equal(r.ok, true);
  assert.equal(r.origin, "https://a.de");
});

test("http zu privater Adresse ist ok, aber insecure", () => {
  assert.deepEqual(normalize("http://192.168.1.4:8000"), {
    ok: true, origin: "http://192.168.1.4:8000", insecure: true,
  });
});

for (const addr of [
  "http://localhost:8000", "http://127.0.0.1", "http://10.1.2.3",
  "http://172.16.0.1", "http://172.20.1.1", "http://172.31.255.255",
  "http://100.64.0.1", "http://100.127.255.254",
  "http://x.ts.net", "http://nas.local",
]) {
  test(`http privat erlaubt: ${addr}`, () => {
    const r = normalize(addr);
    assert.equal(r.ok, true);
    assert.equal(r.insecure, true);
  });
}

for (const addr of [
  "http://beispiel.de", "http://172.32.1.1", "http://172.15.0.1",
  "http://100.63.255.255", "http://100.128.0.1", "http://8.8.8.8",
  "http://192.169.0.1", "http://11.0.0.1", "http://evilts.net",
  "http://local", "http://x.local.evil.de",
]) {
  test(`http öffentlich abgewiesen: ${addr}`, () => {
    assert.deepEqual(normalize(addr), { ok: false, reason: "plain_http_public" });
  });
}

test("https zu IP ist nie insecure", () => {
  assert.deepEqual(normalize("https://192.168.1.4"), {
    ok: true, origin: "https://192.168.1.4", insecure: false,
  });
});

test("fremdes Schema → scheme", () => {
  assert.deepEqual(normalize("ftp://x"), { ok: false, reason: "scheme" });
  assert.deepEqual(normalize("javascript://x"), { ok: false, reason: "scheme" });
});

test("leer → empty", () => {
  assert.deepEqual(normalize(""), { ok: false, reason: "empty" });
  assert.deepEqual(normalize("   \n"), { ok: false, reason: "empty" });
});

test("Unsinn → invalid", () => {
  for (const bad of ["http://", "https://a b.de", "https://:8000", "https://user:pw@a.de", "mailto:x", "a.de:99999"]) {
    assert.deepEqual(normalize(bad), { ok: false, reason: "invalid" }, bad);
  }
});

test("kein String → empty bzw. invalid", () => {
  assert.deepEqual(normalize(undefined), { ok: false, reason: "empty" });
  assert.deepEqual(normalize(null), { ok: false, reason: "empty" });
  assert.deepEqual(normalize(42), { ok: false, reason: "invalid" });
});
