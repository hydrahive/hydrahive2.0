// Server-Liste der Erweiterung (vom Nutzer gepflegt, nichts fest eingebaut).
//
// Server = {id, name, description, origin, insecure, key, keyId, order}
// Fehler tragen ein Feld `code`: "duplicate" | "invalid" | "not_found" | "stale".

import { normalize } from "./address.js";

const STORAGE_KEY = "servers";
const MAX_NAME = 100;
const MAX_DESCRIPTION = 500;

export class ServerError extends Error {
  constructor(code, message = code) {
    super(message);
    this.name = "ServerError";
    this.code = code;
  }
}

function clean(text, max) {
  return typeof text === "string" ? text.trim().slice(0, max) : "";
}

function newId() {
  return globalThis.crypto.randomUUID();
}

function isServer(x) {
  return x !== null && typeof x === "object" && typeof x.id === "string" && typeof x.origin === "string";
}

export function createStore(storage) {
  // Alle Änderungen laufen hintereinander, damit zwei gleichzeitige Aufrufe
  // (z. B. zwei add mit derselben Adresse) sich nicht überschreiben.
  let queue = Promise.resolve();
  const serial = (fn) => {
    const run = queue.then(fn, fn);
    queue = run.catch(() => {});
    return run;
  };

  async function load() {
    const raw = await storage.get(STORAGE_KEY);
    if (!Array.isArray(raw)) return [];
    return raw
      .filter(isServer)
      .map((s, i) => ({
        id: s.id,
        name: typeof s.name === "string" ? s.name : s.origin,
        description: typeof s.description === "string" ? s.description : "",
        origin: s.origin,
        insecure: s.insecure === true,
        key: typeof s.key === "string" && s.key !== "" ? s.key : null,
        keyId: typeof s.keyId === "string" && s.keyId !== "" ? s.keyId : null,
        order: Number.isFinite(s.order) ? s.order : i,
      }))
      .sort((a, b) => a.order - b.order);
  }

  async function save(list) {
    const dense = list.map((s, i) => ({ ...s, order: i }));
    await storage.set(STORAGE_KEY, dense);
    return dense;
  }

  function find(list, id) {
    const idx = list.findIndex((s) => s.id === id);
    if (idx < 0) throw new ServerError("not_found");
    return idx;
  }

  function checkAddress(address, list, exceptId = null) {
    const r = normalize(address);
    if (!r.ok) throw new ServerError("invalid", r.reason);
    if (list.some((s) => s.origin === r.origin && s.id !== exceptId)) {
      throw new ServerError("duplicate");
    }
    return r;
  }

  return {
    list: () => serial(load),

    add: ({ name, description, address } = {}) =>
      serial(async () => {
        const list = await load();
        const r = checkAddress(address, list);
        const server = {
          id: newId(),
          name: clean(name, MAX_NAME) || new URL(r.origin).host,
          description: clean(description, MAX_DESCRIPTION),
          origin: r.origin,
          insecure: r.insecure,
          key: null,
          keyId: null,
          order: list.length,
        };
        await save([...list, server]);
        return server;
      }),

    // Erlaubt: name, description, address. Alles andere (id, key, order) wird ignoriert.
    // Neue Adresse → Schlüssel wird verworfen (er gehört zum alten Server).
    update: (id, patch = {}) =>
      serial(async () => {
        const list = await load();
        const idx = find(list, id);
        const next = { ...list[idx] };
        if ("name" in patch) next.name = clean(patch.name, MAX_NAME) || next.name;
        if ("description" in patch) next.description = clean(patch.description, MAX_DESCRIPTION);
        if ("address" in patch) {
          const r = checkAddress(patch.address, list, id);
          if (r.origin !== next.origin) {
            next.key = null;
            next.keyId = null;
          }
          next.origin = r.origin;
          next.insecure = r.insecure;
        }
        list[idx] = next;
        const saved = await save(list);
        return saved[idx];
      }),

    remove: (id) =>
      serial(async () => {
        const list = await load();
        const idx = find(list, id);
        list.splice(idx, 1);
        await save(list);
      }),

    move: (id, direction) =>
      serial(async () => {
        if (direction !== "up" && direction !== "down") throw new ServerError("invalid");
        const list = await load();
        const idx = find(list, id);
        const target = direction === "up" ? idx - 1 : idx + 1;
        if (target >= 0 && target < list.length) {
          [list[idx], list[target]] = [list[target], list[idx]];
        }
        await save(list);
      }),

    setKey: (id, value) =>
      serial(async () => {
        const list = await load();
        const idx = find(list, id);
        if (value === null) {
          list[idx] = { ...list[idx], key: null, keyId: null };
        } else {
          const ok = value && typeof value.key === "string" && value.key !== "" &&
            typeof value.keyId === "string" && value.keyId !== "";
          if (!ok || typeof value.origin !== "string" || value.origin === "") throw new ServerError("invalid");
          // Der Schlüssel gehört zu der Adresse, gegen die gekoppelt wurde. Hat der Nutzer die Adresse
          // inzwischen geändert, wäre er sonst beim falschen Server gelandet (Sicherheits-Review #852).
          if (list[idx].origin !== value.origin) throw new ServerError("stale");
          list[idx] = { ...list[idx], key: value.key, keyId: value.keyId };
        }
        const saved = await save(list);
        return saved[idx];
      }),
  };
}
