import { test } from "node:test";
import assert from "node:assert/strict";
import { createChromeStorage, createMemoryStorage } from "../src/storage.js";

test("Speicher im Arbeitsspeicher: get/set, Kopie", async () => {
  const s = createMemoryStorage();
  assert.equal(await s.get("servers"), undefined);
  const v = [{ a: 1 }];
  await s.set("servers", v);
  v[0].a = 2;
  assert.deepEqual(await s.get("servers"), [{ a: 1 }]);
});

test("Chrome-Speicher kapselt chrome.storage.local", async () => {
  const data = {};
  const area = {
    get: async (k) => (k in data ? { [k]: data[k] } : {}),
    set: async (o) => Object.assign(data, o),
  };
  const s = createChromeStorage({ storage: { local: area, sync: null } });
  await s.set("servers", [1]);
  assert.deepEqual(data, { servers: [1] });
  assert.deepEqual(await s.get("servers"), [1]);
  assert.equal(await s.get("fehlt"), undefined);
});

test("Chrome-Speicher ohne chrome.storage.local → Fehler", () => {
  assert.throws(() => createChromeStorage({}), /storage/);
});
