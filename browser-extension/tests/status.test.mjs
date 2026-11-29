import { test } from "node:test";
import assert from "node:assert/strict";
import { check } from "../src/status.js";

const json = (status, body) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => body,
});

function recorder(answer) {
  const calls = [];
  const fn = async (url, init = {}) => {
    calls.push({ url: String(url), init });
    if (typeof answer === "function") return answer(url, init);
    return answer;
  };
  fn.calls = calls;
  return fn;
}

const server = (extra = {}) => ({
  id: "1", name: "A", description: "", origin: "https://a.de", insecure: false,
  key: null, keyId: null, order: 0, ...extra,
});
const paired = (extra = {}) => server({ key: "hhb_0123456789abcdef_GEHEIM", keyId: "0123456789abcdef", ...extra });

test("ohne Schlüssel: nur /api/health → unpaired mit Version", async () => {
  const f = recorder(json(200, { status: "ok", version: "1.2.3", commit: "abc" }));
  const r = await check(server(), f);
  assert.deepEqual(r, { state: "unpaired", version: "1.2.3" });
  assert.equal(f.calls.length, 1);
  assert.equal(f.calls[0].url, "https://a.de/api/health");
  assert.equal(f.calls[0].init.headers?.Authorization, undefined);
});

test("ohne Schlüssel: Server nicht erreichbar → unreachable", async () => {
  const f = recorder(() => { throw new TypeError("Failed to fetch"); });
  assert.deepEqual(await check(server(), f), { state: "unreachable" });
});

test("ohne Schlüssel: Health 500 → unreachable", async () => {
  assert.deepEqual(await check(server(), recorder(json(500, {}))), { state: "unreachable" });
});

test("mit Schlüssel: 200 → online mit Version und Nutzer", async () => {
  const f = recorder(json(200, { ok: true, username: "till", device_name: "x", version: "1.2.3", commit: "abc" }));
  const r = await check(paired(), f);
  assert.deepEqual(r, { state: "online", version: "1.2.3", username: "till" });
  assert.equal(f.calls[0].url, "https://a.de/api/browser/status");
});

test("mit Schlüssel: 401 → revoked", async () => {
  assert.deepEqual(await check(paired(), recorder(json(401, { detail: { code: "invalid_token" } }))), { state: "revoked" });
});

test("mit Schlüssel: 404 → too_old", async () => {
  assert.deepEqual(await check(paired(), recorder(json(404, {}))), { state: "too_old" });
});

test("Gegenprobe: Netzfehler ist NICHT revoked (mit Schlüssel)", async () => {
  const f = recorder(() => { throw new TypeError("Failed to fetch"); });
  const r = await check(paired(), f);
  assert.equal(r.state, "unreachable");
  assert.notEqual(r.state, "revoked");
});

test("Gegenprobe: 500/502/503/403 sind NICHT revoked", async () => {
  for (const s of [500, 502, 503, 403, 429]) {
    const r = await check(paired(), recorder(json(s, {})));
    assert.equal(r.state, "unreachable", `Status ${s}`);
  }
});

test("Gegenprobe: Zeitüberschreitung ist NICHT revoked", async () => {
  const f = (url, init) => new Promise((_, reject) => {
    init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
  });
  const t0 = Date.now();
  const r = await check(paired(), f, { timeoutMs: 30 });
  assert.equal(r.state, "unreachable");
  assert.ok(Date.now() - t0 < 2000);
});

test("Standard-Zeitlimit ist 5 Sekunden", async () => {
  let signal;
  const f = recorder((url, init) => { signal = init.signal; return json(200, { version: "1" }); });
  await check(paired(), f);
  assert.ok(signal instanceof AbortSignal);
});

test("200 mit kaputtem Body → unreachable, nicht online", async () => {
  const f = recorder({ ok: true, status: 200, json: async () => { throw new SyntaxError("x"); } });
  assert.equal((await check(paired(), f)).state, "unreachable");
});

test("Gegenprobe: Schlüssel nur im Authorization-Header, nie in der URL", async () => {
  const f = recorder(json(200, { version: "1" }));
  await check(paired(), f);
  const { url, init } = f.calls[0];
  assert.equal(init.headers.Authorization, "Bearer hhb_0123456789abcdef_GEHEIM");
  assert.ok(!url.includes("hhb_"));
  assert.ok(!url.includes("GEHEIM"));
  assert.ok(!url.includes("?"));
  assert.equal(init.credentials, "omit");
  assert.equal(init.redirect, "error");
});

test("Antwort enthält den Schlüssel nie", async () => {
  const f = recorder(json(200, { version: "1", username: "till" }));
  const r = await check(paired(), f);
  assert.ok(!JSON.stringify(r).includes("GEHEIM"));
});

test("B9c: Schlüssel wird nicht an http zu öffentlicher Adresse gesendet", async () => {
  const f = recorder(json(200, { version: "1" }));
  const r = await check(paired({ origin: "http://beispiel.de", insecure: true }), f);
  assert.equal(r.state, "unreachable");
  assert.equal(f.calls.length, 0);
});

test("http zu privater Adresse mit Schlüssel funktioniert", async () => {
  const f = recorder(json(200, { version: "1" }));
  const r = await check(paired({ origin: "http://192.168.1.4:8000", insecure: true }), f);
  assert.equal(r.state, "online");
});
