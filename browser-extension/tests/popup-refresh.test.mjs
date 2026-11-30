// Das Popup läuft hier mit einem winzigen Browser-Ersatz (tests/_fake-browser.mjs) und „Neu prüfen“ wird wirklich gedrückt.
// Auslöser: Till 30.11.2026 – „wenn ich Neu prüfen klicke passiert nichts, keine Ausgabe, kein Text“.
import { test } from "node:test";
import assert from "node:assert/strict";
import { installBrowser, wait } from "./_fake-browser.mjs";

const UHR = /^Geprüft um \d\d:\d\d:\d\d$/;

async function startPopup(opts = {}) {
  const env = installBrowser("popup.html", opts);
  await import(`../popup.js?x=${Math.random()}`);
  await wait((opts.delayMs ?? 30) * 4);
  return env;
}

test("popup.html enthält jede ID, die popup.js sucht (sonst bliebe das Popup im echten Chrome tot)", async () => {
  const { known } = installBrowser("popup.html");
  for (const id of ["list", "refresh", "checked", "open-options"]) assert.ok(known.has(id), `id="${id}" fehlt in popup.html`);
});

test("Neu prüfen: Knopf zeigt „Wird geprüft …“ und ist gesperrt, danach „Neu prüfen“ und die Uhrzeit", async () => {
  const { byId } = await startPopup({ delayMs: 40 });
  const knopf = byId.refresh;
  assert.equal(knopf._text, "Neu prüfen");
  assert.equal(knopf.disabled, false);
  assert.match(byId.checked._text, UHR);

  knopf.click();
  await wait(10);
  assert.equal(knopf._text, "Wird geprüft …");
  assert.equal(knopf.disabled, true);
  assert.equal(byId.checked._text, "", "alte Uhrzeit darf während der Prüfung nicht stehen bleiben");

  await wait(200);
  assert.equal(knopf._text, "Neu prüfen");
  assert.equal(knopf.disabled, false);
  assert.match(byId.checked._text, UHR);
});

test("Neu prüfen: mehrere schnelle Klicks lösen nur eine Prüfung aus", async () => {
  const { byId, state } = await startPopup({ delayMs: 40 });
  const vorher = state.calls;
  byId.refresh.click(); byId.refresh.click(); byId.refresh.click();
  await wait(250);
  assert.equal(state.calls - vorher, 1);
});

test("Neu prüfen: Netzfehler zeigt „Nicht erreichbar“ in der Liste, der Knopf wird wieder frei", async () => {
  const { byId } = await startPopup({ delayMs: 10 });
  globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
  byId.refresh.click();
  await wait(150);
  assert.match(byId.list.flat(), /Nicht erreichbar/);
  assert.equal(byId.refresh.disabled, false);
  assert.equal(byId.refresh._text, "Neu prüfen");
});

test("Neu prüfen: kann die Server-Liste nicht gelesen werden, zeigt das Popup einen Fehler statt einer alten Uhrzeit", async () => {
  const { byId } = await startPopup({ delayMs: 10 });
  assert.match(byId.checked._text, UHR, "Voraussetzung: erst steht eine Uhrzeit da");
  globalThis.chrome.storage.local.get = async () => { throw new Error("Speicher nicht lesbar"); };
  byId.refresh.click();
  await wait(100);
  assert.doesNotMatch(byId.checked._text, UHR, "alte Uhrzeit täuscht eine Prüfung vor");
  assert.equal(byId.checked._text, "Prüfung fehlgeschlagen");
  assert.equal(byId.refresh.disabled, false, "Knopf bliebe sonst für immer gesperrt");
  assert.equal(byId.refresh._text, "Neu prüfen");
});

test("Server-Liste leer: Hinweis statt Fehler, und trotzdem eine Prüfzeit", async () => {
  const { byId } = await startPopup({ servers: [] });
  assert.match(byId.list.flat(), /Noch kein Server eingetragen/);
  assert.match(byId.checked._text, UHR);
});
