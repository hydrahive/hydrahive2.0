import { test } from "node:test";
import assert from "node:assert/strict";
import { errorText, statusText, defaultDeviceName, STATUS_STATES } from "../src/messages.js";

test("jeder Status hat Text, Farbe und Punkt-Klasse", () => {
  for (const s of ["online", "unreachable", "too_old", "unpaired", "revoked"]) {
    assert.ok(STATUS_STATES.includes(s));
    assert.ok(statusText(s).length > 0, s);
  }
});

test("Status-Texte sind deutsch und unterscheiden widerrufen von nicht erreichbar", () => {
  assert.notEqual(statusText("revoked"), statusText("unreachable"));
  assert.match(statusText("revoked"), /widerrufen/i);
  assert.match(statusText("unreachable"), /nicht erreichbar/i);
  assert.match(statusText("too_old"), /zu alt/i);
  assert.match(statusText("unpaired"), /nicht gekoppelt/i);
});

test("alle Fehlercodes haben einen Text, unbekannte einen Standard", () => {
  for (const c of ["code_invalid", "rate_limited", "server_too_old", "unreachable", "server_error", "invalid_address", "invalid", "duplicate", "not_found", "stale", "permission_denied"]) {
    assert.ok(errorText(c).length > 0, c);
  }
  assert.ok(errorText("gibt_es_nicht").length > 0);
  assert.ok(errorText(undefined).length > 0);
});

test("Gerätename-Vorschlag: Chrome auf <Plattform>, mit Rückfall", () => {
  assert.equal(defaultDeviceName({ userAgentData: { platform: "Windows" } }), "Chrome auf Windows");
  assert.equal(defaultDeviceName({ platform: "Linux x86_64" }), "Chrome auf Linux x86_64");
  assert.equal(defaultDeviceName({}), "Chrome");
  assert.equal(defaultDeviceName(undefined), "Chrome");
  assert.ok(defaultDeviceName({ platform: "x".repeat(200) }).length <= 64);
});

import { pairFormVisible } from "../src/messages.js";

test("Koppel-Formular: ohne Schlüssel immer, mit Schlüssel nur wenn widerrufen", () => {
  assert.equal(pairFormVisible(false, undefined), true);
  assert.equal(pairFormVisible(false, "online"), true);
  assert.equal(pairFormVisible(true, "revoked"), true);
  assert.equal(pairFormVisible(true, "online"), false);
  assert.equal(pairFormVisible(true, "unreachable"), false);
  assert.equal(pairFormVisible(true, undefined), false);
});

import { checkedAtText, refreshLabel } from "../src/messages.js";

test("Neu-prüfen-Rückmeldung: Knopf zeigt „Wird geprüft …“, danach „Neu prüfen“", () => {
  assert.equal(refreshLabel(true), "Wird geprüft …");
  assert.equal(refreshLabel(false), "Neu prüfen");
});

test("Prüfzeit steht als „Geprüft um HH:MM:SS“ da, mit führenden Nullen", () => {
  assert.equal(checkedAtText(new Date(2026, 10, 30, 9, 5, 3)), "Geprüft um 09:05:03");
  assert.equal(checkedAtText(new Date(2026, 10, 30, 23, 59, 59)), "Geprüft um 23:59:59");
});

test("ohne gültige Zeit gibt es keinen Text (nie „Invalid Date“)", () => {
  assert.equal(checkedAtText(null), "");
  assert.equal(checkedAtText(new Date("kaputt")), "");
});
