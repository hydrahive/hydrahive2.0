import { test } from "node:test";
import assert from "node:assert/strict";
import { createStore } from "../src/servers.js";
import { createMemoryStorage } from "../src/storage.js";

const mk = () => {
  const storage = createMemoryStorage();
  return { storage, store: createStore(storage) };
};
const srv = (n, a) => ({ name: n, description: `d-${n}`, address: a });

test("leere Liste am Anfang", async () => {
  assert.deepEqual(await mk().store.list(), []);
});

test("add liefert vollständigen Server", async () => {
  const { store } = mk();
  const x = await store.add({ name: " Home ", description: "daheim", address: "https://Home.de/x" });
  assert.equal(x.name, "Home");
  assert.equal(x.description, "daheim");
  assert.equal(x.origin, "https://home.de");
  assert.equal(x.insecure, false);
  assert.equal(x.key, null);
  assert.equal(x.keyId, null);
  assert.equal(x.order, 0);
  assert.equal(typeof x.id, "string");
  assert.ok(x.id.length > 0);
});

test("leerer Name → Rechnername", async () => {
  const { store } = mk();
  const x = await store.add({ name: "  ", address: "https://a.de:8443" });
  assert.equal(x.name, "a.de:8443");
  assert.equal(x.description, "");
});

test("Duplikat (https://A.de und https://a.de/x) → duplicate", async () => {
  const { store } = mk();
  await store.add(srv("A", "https://A.de"));
  await assert.rejects(store.add(srv("B", "https://a.de/x")), { code: "duplicate" });
  assert.equal((await store.list()).length, 1);
});

test("ungültige Adresse → invalid, nichts gespeichert", async () => {
  const { store } = mk();
  await assert.rejects(store.add(srv("A", "ftp://x")), { code: "invalid" });
  await assert.rejects(store.add(srv("A", "http://beispiel.de")), { code: "invalid" });
  await assert.rejects(store.add(srv("A", "")), { code: "invalid" });
  assert.deepEqual(await store.list(), []);
});

test("zwei gleichzeitige add mit gleicher Adresse: genau eins", async () => {
  const { store } = mk();
  const r = await Promise.allSettled([
    store.add(srv("A", "https://a.de")), store.add(srv("B", "https://a.de")),
  ]);
  assert.equal(r.filter((x) => x.status === "fulfilled").length, 1);
  assert.equal((await store.list()).length, 1);
});

test("order fortlaufend und list sortiert", async () => {
  const { store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  const b = await store.add(srv("B", "https://b.de"));
  const c = await store.add(srv("C", "https://c.de"));
  assert.deepEqual([a.order, b.order, c.order], [0, 1, 2]);
  assert.deepEqual((await store.list()).map((x) => x.name), ["A", "B", "C"]);
});

test("move stabil: up/down, Rand ist No-op", async () => {
  const { store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  const b = await store.add(srv("B", "https://b.de"));
  const c = await store.add(srv("C", "https://c.de"));
  const names = async () => (await store.list()).map((x) => x.name).join("");
  await store.move(c.id, "up");
  assert.equal(await names(), "ACB");
  await store.move(a.id, "up");
  assert.equal(await names(), "ACB");
  await store.move(c.id, "down");
  assert.equal(await names(), "ABC");
  await store.move(c.id, "down");
  assert.equal(await names(), "ABC");
  assert.deepEqual((await store.list()).map((x) => x.order), [0, 1, 2]);
  await store.move(b.id, "down");
  assert.equal(await names(), "ACB");
});

test("move mit falscher Richtung oder unbekannter id → Fehler", async () => {
  const { store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  await assert.rejects(store.move(a.id, "links"), { code: "invalid" });
  await assert.rejects(store.move("nix", "up"), { code: "not_found" });
});

test("update ändert Name und Beschreibung, nicht id/key/order", async () => {
  const { store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  await store.setKey(a.id, { key: "hhb_x", keyId: "k1", origin: a.origin });
  const u = await store.update(a.id, { name: "Neu", description: "neu", id: "böse", key: "böse", order: 9 });
  assert.equal(u.name, "Neu");
  assert.equal(u.description, "neu");
  assert.equal(u.id, a.id);
  assert.equal(u.key, "hhb_x");
  assert.equal(u.order, 0);
});

test("update mit neuer Adresse: normalisiert, Duplikat geprüft, Schlüssel verworfen", async () => {
  const { store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  await store.add(srv("B", "https://b.de"));
  await store.setKey(a.id, { key: "hhb_x", keyId: "k1", origin: a.origin });
  await assert.rejects(store.update(a.id, { address: "https://B.de/z" }), { code: "duplicate" });
  await assert.rejects(store.update(a.id, { address: "ftp://x" }), { code: "invalid" });
  assert.equal((await store.list())[0].key, "hhb_x");
  const same = await store.update(a.id, { address: "https://A.de/y" });
  assert.equal(same.key, "hhb_x");
  const moved = await store.update(a.id, { address: "https://c.de" });
  assert.equal(moved.origin, "https://c.de");
  assert.equal(moved.key, null);
  assert.equal(moved.keyId, null);
});

test("update unbekannte id → not_found", async () => {
  await assert.rejects(mk().store.update("nix", { name: "x" }), { code: "not_found" });
});

test("remove löscht Server samt Schlüssel, order wird dicht", async () => {
  const { store, storage } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  await store.add(srv("B", "https://b.de"));
  await store.setKey(a.id, { key: "hhb_geheim", keyId: "k1", origin: a.origin });
  await store.remove(a.id);
  const list = await store.list();
  assert.deepEqual(list.map((x) => x.name), ["B"]);
  assert.equal(list[0].order, 0);
  assert.ok(!JSON.stringify(await storage.get("servers")).includes("hhb_geheim"));
  await assert.rejects(store.remove(a.id), { code: "not_found" });
});

test("setKey setzt und löscht Schlüssel", async () => {
  const { store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  const x = await store.setKey(a.id, { key: "hhb_x", keyId: "k1", origin: a.origin });
  assert.equal(x.key, "hhb_x");
  assert.equal(x.keyId, "k1");
  const y = await store.setKey(a.id, null);
  assert.equal(y.key, null);
  assert.equal(y.keyId, null);
  await assert.rejects(store.setKey(a.id, { key: "", keyId: "k", origin: a.origin }), { code: "invalid" });
  await assert.rejects(store.setKey("nix", null), { code: "not_found" });
});

test("B1: Liste überlebt neues createStore auf demselben Speicher", async () => {
  const { storage, store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  await store.add(srv("B", "http://192.168.1.4:8000"));
  await store.move(a.id, "down");
  await store.setKey(a.id, { key: "hhb_x", keyId: "k1", origin: a.origin });
  const list = await createStore(storage).list();
  assert.deepEqual(list.map((x) => x.name), ["B", "A"]);
  assert.equal(list[0].insecure, true);
  assert.equal(list[1].key, "hhb_x");
});

test("list gibt Kopien: Änderung am Ergebnis ändert den Speicher nicht", async () => {
  const { store } = mk();
  await store.add(srv("A", "https://a.de"));
  (await store.list())[0].name = "manipuliert";
  assert.equal((await store.list())[0].name, "A");
});

test("beschädigte Daten im Speicher → leere Liste statt Absturz", async () => {
  const storage = createMemoryStorage();
  await storage.set("servers", "kaputt");
  assert.deepEqual(await createStore(storage).list(), []);
});

test("setKey ohne Adresse wird abgelehnt (Schlüssel gehört immer zu einer Adresse)", async () => {
  const { store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  await assert.rejects(store.setKey(a.id, { key: "hhb_x", keyId: "k1" }), { code: "invalid" });
  assert.equal((await store.list())[0].key, null);
});

test("Sicherheit: Adresse während des Koppelns geändert → Schlüssel von A landet nicht bei B", async () => {
  const { store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  const gekoppeltMit = a.origin; // pair() lief gegen diese Adresse
  await store.update(a.id, { address: "https://b.de" }); // Nutzer ändert die Adresse, während die Antwort noch aussteht
  await assert.rejects(
    store.setKey(a.id, { key: "hhb_von_a", keyId: "k1", origin: gekoppeltMit }),
    { code: "stale" },
  );
  const [b] = await store.list();
  assert.equal(b.origin, "https://b.de");
  assert.equal(b.key, null);
  assert.equal(b.keyId, null);
});

test("Sicherheit: Server währenddessen entfernt → setKey wirft not_found, nichts wird gespeichert", async () => {
  const { store } = mk();
  const a = await store.add(srv("A", "https://a.de"));
  await store.remove(a.id);
  await assert.rejects(store.setKey(a.id, { key: "hhb_x", keyId: "k1", origin: a.origin }), { code: "not_found" });
  assert.deepEqual(await store.list(), []);
});
