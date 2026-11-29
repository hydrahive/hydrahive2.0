import { test } from "node:test";
import assert from "node:assert/strict";
import { pair, ApiError } from "../src/api.js";

const json = (status, body) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => body,
});

// Merkt sich alle Aufrufe, antwortet mit `answer`.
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

const OK = json(200, { key: "hhb_0123456789abcdef_AAAA", key_id: "0123456789abcdef", username: "till" });

test("pair 200 → key, keyId, username", async () => {
  const f = recorder(OK);
  const r = await pair("https://a.de", "ABCD-1234", "Mein Chrome", f);
  assert.deepEqual(r, { key: "hhb_0123456789abcdef_AAAA", keyId: "0123456789abcdef", username: "till" });
  assert.equal(f.calls.length, 1);
  assert.equal(f.calls[0].url, "https://a.de/api/browser/pair");
  assert.equal(f.calls[0].init.method, "POST");
  assert.deepEqual(JSON.parse(f.calls[0].init.body), { code: "ABCD-1234", device_name: "Mein Chrome" });
});

test("pair: Code mit Leerzeichen/Zeilenumbruch wird vor dem Senden getrimmt", async () => {
  const f = recorder(OK);
  await pair("https://a.de", "  ABCD-1234 \r\n", "  Mein Chrome ", f);
  assert.deepEqual(JSON.parse(f.calls[0].init.body), { code: "ABCD-1234", device_name: "Mein Chrome" });
});

test("pair: leerer Code → code_invalid ohne Anfrage", async () => {
  const f = recorder(OK);
  await assert.rejects(pair("https://a.de", " \n", "x", f), { code: "code_invalid" });
  assert.equal(f.calls.length, 0);
});

test("pair: leerer Gerätename → invalid ohne Anfrage", async () => {
  const f = recorder(OK);
  await assert.rejects(pair("https://a.de", "ABCD", "  ", f), { code: "invalid" });
  assert.equal(f.calls.length, 0);
});

for (const [status, code] of [[401, "code_invalid"], [429, "rate_limited"], [404, "server_too_old"], [500, "server_error"], [403, "server_error"]]) {
  test(`pair ${status} → ${code}`, async () => {
    const f = recorder(json(status, { detail: { code: "x" } }));
    await assert.rejects(pair("https://a.de", "ABCD", "x", f), (e) => e instanceof ApiError && e.code === code);
  });
}

test("pair: Netzfehler → unreachable", async () => {
  const f = recorder(() => { throw new TypeError("Failed to fetch"); });
  await assert.rejects(pair("https://a.de", "ABCD", "x", f), { code: "unreachable" });
});

test("pair: 200 mit kaputtem Body → server_error", async () => {
  for (const body of [null, {}, { key: "", key_id: "k" }, { key: "hhb_x", key_id: 5 }]) {
    const f = recorder(json(200, body));
    await assert.rejects(pair("https://a.de", "ABCD", "x", f), { code: "server_error" });
  }
  const bad = recorder({ ok: true, status: 200, json: async () => { throw new SyntaxError("x"); } });
  await assert.rejects(pair("https://a.de", "ABCD", "x", bad), { code: "server_error" });
});

test("Gegenprobe: Code und Schlüssel stehen nie in der URL, Pair sendet keinen Authorization-Header", async () => {
  const f = recorder(OK);
  await pair("https://a.de", "GEHEIMER-CODE", "x", f);
  const { url, init } = f.calls[0];
  assert.ok(!url.includes("GEHEIMER-CODE"));
  assert.ok(!url.includes("hhb_"));
  assert.ok(!url.includes("?"));
  assert.equal(init.headers?.Authorization, undefined);
  assert.equal(init.credentials, "omit");
});

test("Fehler enthalten weder Code noch Schlüssel im Text", async () => {
  const f = recorder(json(401, { detail: { code: "pairing_code_invalid" } }));
  try {
    await pair("https://a.de", "GEHEIMER-CODE", "x", f);
    assert.fail("hätte werfen müssen");
  } catch (e) {
    assert.ok(!String(e.message).includes("GEHEIMER-CODE"));
    assert.ok(!JSON.stringify(e).includes("GEHEIMER-CODE"));
  }
});

test("B9c: http zu öffentlicher Adresse → nichts gesendet", async () => {
  const f = recorder(OK);
  await assert.rejects(pair("http://beispiel.de", "ABCD", "x", f), { code: "invalid_address" });
  assert.equal(f.calls.length, 0);
});

test("http zu privater Adresse ist erlaubt", async () => {
  const f = recorder(OK);
  await pair("http://192.168.1.4:8000", "ABCD", "x", f);
  assert.equal(f.calls[0].url, "http://192.168.1.4:8000/api/browser/pair");
});

test("Adresse mit Pfad wird abgewiesen (nur origin)", async () => {
  const f = recorder(OK);
  await assert.rejects(pair("https://a.de/pfad", "ABCD", "x", f), { code: "invalid_address" });
  assert.equal(f.calls.length, 0);
});

test("Zeitüberschreitung → unreachable", async () => {
  const f = (url, init) => new Promise((_, reject) => {
    init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
  });
  await assert.rejects(pair("https://a.de", "ABCD", "x", f, { timeoutMs: 20 }), { code: "unreachable" });
});
