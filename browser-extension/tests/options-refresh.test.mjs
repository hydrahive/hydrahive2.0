// Dieselbe Rückmeldung in den Optionen (options.js). Der Test drückt „Neu prüfen“ wirklich.
import { test } from "node:test";
import assert from "node:assert/strict";
import { installBrowser, wait } from "./_fake-browser.mjs";

const UHR = /^Geprüft um \d\d:\d\d:\d\d$/;

async function startOptions(opts = {}) {
  const env = installBrowser("options.html", opts);
  await import(`../options.js?x=${Math.random()}`);
  await wait((opts.delayMs ?? 30) * 4);
  return env;
}

test("options.html enthält jede ID, die options.js sucht", () => {
  const { known } = installBrowser("options.html");
  for (const id of ["servers", "feedback", "add-form", "refresh", "checked"]) assert.ok(known.has(id), `id="${id}" fehlt in options.html`);
});

test("Optionen: der erste Aufbau zeigt die Server und eine Prüfzeit", async () => {
  const { byId } = await startOptions();
  assert.match(byId.servers.flat(), /S .*beispiel\.local|beispiel\.local/);
  assert.match(byId.checked._text, UHR);
  assert.equal(byId.refresh._text, "Neu prüfen");
  assert.equal(byId.refresh.disabled, false);
});

test("Optionen: Neu prüfen sperrt den Knopf, zeigt „Wird geprüft …“ und danach wieder die Uhrzeit", async () => {
  const { byId } = await startOptions({ delayMs: 40 });
  byId.refresh.click();
  await wait(10);
  assert.equal(byId.refresh._text, "Wird geprüft …");
  assert.equal(byId.refresh.disabled, true);
  assert.equal(byId.checked._text, "");
  await wait(250);
  assert.equal(byId.refresh._text, "Neu prüfen");
  assert.equal(byId.refresh.disabled, false);
  assert.match(byId.checked._text, UHR);
});

test("Optionen: mehrere schnelle Klicks lösen nur eine Prüfung aus", async () => {
  const { byId, state } = await startOptions({ delayMs: 40 });
  const vorher = state.calls;
  byId.refresh.click(); byId.refresh.click(); byId.refresh.click();
  await wait(300);
  assert.equal(state.calls - vorher, 1);
});

test("Optionen: kann die Liste nicht gelesen werden, steht ein Fehler da, keine alte Uhrzeit, und der Knopf wird frei", async () => {
  const { byId } = await startOptions({ delayMs: 10 });
  assert.match(byId.checked._text, UHR);
  globalThis.chrome.storage.local.get = async () => { throw new Error("Speicher nicht lesbar"); };
  byId.refresh.click();
  await wait(100);
  assert.equal(byId.checked._text, "Prüfung fehlgeschlagen");
  assert.equal(byId.refresh.disabled, false);
  assert.equal(byId.refresh._text, "Neu prüfen");
});

test("Optionen: Wird während einer laufenden Prüfung ein Server hinzugefügt, erscheint er trotzdem (die Aktion geht nicht im „busy“ unter)", async () => {
  const { byId } = await startOptions({ delayMs: 80 });
  // FormData liefert die Eingaben des Hinzufügen-Formulars
  Object.defineProperty(globalThis, "FormData", { configurable: true, writable: true, value: class {
    get(name) { return { name: "Neuer", address: "https://neu.local", description: "" }[name] ?? ""; }
  } });
  byId.refresh.click();                  // Prüfung läuft (80 ms pro Anfrage)
  await wait(10);
  assert.equal(byId.refresh.disabled, true, "Voraussetzung: die Prüfung läuft noch");
  byId["add-form"].listeners.submit.forEach((f) => f({ preventDefault() {} }));   // Nutzer klickt „Hinzufügen“
  await wait(700);
  assert.match(byId.servers.flat(), /Neuer/, "der neue Server muss in der Liste stehen");
  assert.equal(byId.refresh.disabled, false);
});
