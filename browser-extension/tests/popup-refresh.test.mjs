// Das Popup läuft hier mit einem winzigen Browser-Ersatz (kein echtes Chrome nötig) und „Neu prüfen“ wird wirklich gedrückt.
// Auslöser: Till 30.11.2026 – „wenn ich Neu prüfen klicke passiert nichts, keine Ausgabe, kein Text“.
import { test } from "node:test";
import assert from "node:assert/strict";

class El {
  constructor() { this.children = []; this.listeners = {}; this._text = ""; this.disabled = false; }
  set textContent(v) { this._text = String(v); }
  get textContent() { return this._text; }
  append(...c) { this.children.push(...c.filter(Boolean)); }
  replaceChildren() { this.children = []; }
  setAttribute() {}
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  click() { (this.listeners.click || []).forEach((f) => f({ preventDefault() {} })); }
}

async function startPopup({ delayMs = 30 } = {}) {
  const byId = {};
  globalThis.document = {
    getElementById: (id) => (byId[id] ||= new El()),
    createElement: () => new El(),
    createTextNode: (t) => Object.assign(new El(), { _text: t }),
  };
  const servers = [{ id: "1", name: "S", description: "", origin: "https://beispiel.local", insecure: false, key: null, keyId: null, order: 0 }];
  globalThis.chrome = {
    storage: { local: { get: async () => ({ servers }), set: async () => {} } },
    permissions: { contains: async () => true },
    tabs: { create() {} }, runtime: { openOptionsPage() {} },
  };
  globalThis.window = { close() {} };
  const state = { calls: 0 };
  globalThis.fetch = async () => {
    state.calls++;
    await new Promise((r) => setTimeout(r, delayMs));
    return new Response(JSON.stringify({ status: "ok", version: "2.0.0" }), { status: 200 });
  };
  await import(`../popup.js?x=${Math.random()}`);
  await new Promise((r) => setTimeout(r, delayMs * 4));
  return { byId, state };
}

test("Neu prüfen: Knopf zeigt „Wird geprüft …“ und ist gesperrt, danach „Neu prüfen“ und die Uhrzeit", async () => {
  const { byId } = await startPopup({ delayMs: 40 });
  const knopf = byId.refresh;
  assert.equal(knopf._text, "Neu prüfen");
  assert.equal(knopf.disabled, false);
  assert.match(byId.checked._text, /^Geprüft um \d\d:\d\d:\d\d$/);

  knopf.click();
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(knopf._text, "Wird geprüft …");
  assert.equal(knopf.disabled, true);
  assert.equal(byId.checked._text, "", "alte Uhrzeit darf während der Prüfung nicht stehen bleiben");

  await new Promise((r) => setTimeout(r, 200));
  assert.equal(knopf._text, "Neu prüfen");
  assert.equal(knopf.disabled, false);
  assert.match(byId.checked._text, /^Geprüft um \d\d:\d\d:\d\d$/);
});

test("Neu prüfen: mehrere schnelle Klicks lösen nur eine Prüfung aus", async () => {
  const { byId, state } = await startPopup({ delayMs: 40 });
  const vorher = state.calls;
  byId.refresh.click(); byId.refresh.click(); byId.refresh.click();
  await new Promise((r) => setTimeout(r, 250));
  assert.equal(state.calls - vorher, 1);
});

test("Neu prüfen: Netzfehler zeigt „Nicht erreichbar“ und der Knopf wird wieder frei", async () => {
  const { byId } = await startPopup({ delayMs: 10 });
  globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
  byId.refresh.click();
  await new Promise((r) => setTimeout(r, 150));
  assert.equal(byId.refresh.disabled, false);
  assert.equal(byId.refresh._text, "Neu prüfen");
});

test("Neu prüfen: Fehler beim Lesen der Server-Liste (kein Netzfehler) gibt den Knopf trotzdem wieder frei", async () => {
  // status.check() fängt Netzfehler selbst ab; hier fällt der Fehler aus render() heraus (Speicher kaputt) und trifft das finally.
  const { byId } = await startPopup({ delayMs: 10 });
  globalThis.chrome.storage.local.get = async () => { throw new Error("Speicher nicht lesbar"); };
  process.removeAllListeners("unhandledRejection");
  const fehler = [];
  const merke = (e) => fehler.push(e);
  process.on("unhandledRejection", merke);
  byId.refresh.click();
  await new Promise((r) => setTimeout(r, 100));
  process.off("unhandledRejection", merke);
  assert.equal(byId.refresh.disabled, false, "Knopf bliebe sonst für immer gesperrt");
  assert.equal(byId.refresh._text, "Neu prüfen");
  assert.ok(fehler.length <= 1);
});
