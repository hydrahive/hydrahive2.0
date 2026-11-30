// Winziger Browser-Ersatz für die Oberflächen-Tests (kein echtes Chrome nötig).
// Wichtig: getElementById kennt NUR IDs, die wirklich in der HTML-Datei stehen – sonst liefert er null wie Chrome.
// So wird ein fehlendes Element (z. B. id="refresh" aus popup.html gelöscht) im Test rot statt still erfunden.
import { readFileSync } from "node:fs";

export class El {
  constructor() { this.children = []; this.listeners = {}; this._text = ""; this.disabled = false; this.hidden = false; this.className = ""; this.attrs = {}; }
  set textContent(v) { this._text = String(v); }
  get textContent() { return this._text; }
  append(...c) { this.children.push(...c.filter(Boolean).map((x) => (typeof x === "string" ? Object.assign(new El(), { _text: x }) : x))); }
  replaceChildren() { this.children = []; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  click() { (this.listeners.click || []).forEach((f) => f({ preventDefault() {} })); }
  /** Alle Texte unterhalb dieses Elements, getrennt durch " | ". */
  flat() {
    const out = [];
    const walk = (n) => { if (n._text) out.push(n._text); n.children.forEach(walk); };
    walk(this);
    return out.join(" | ");
  }
}

export function idsIn(htmlFile) {
  const html = readFileSync(new URL(`../${htmlFile}`, import.meta.url), "utf8");
  return new Set([...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]));
}

export function installBrowser(htmlFile, { servers, delayMs = 30 } = {}) {
  const known = idsIn(htmlFile);
  const byId = {};
  Object.defineProperty(globalThis, "document", { configurable: true, writable: true, value: {
    getElementById: (id) => (known.has(id) ? (byId[id] ||= new El()) : null),
    createElement: () => new El(),
    createTextNode: (t) => Object.assign(new El(), { _text: t }),
  } });
  const data = { servers: servers ?? [{ id: "1", name: "S", description: "", origin: "https://beispiel.local", insecure: false, key: null, keyId: null, order: 0 }] };
  globalThis.chrome = {
    storage: { local: { get: async () => ({ servers: data.servers }), set: async (o) => { Object.assign(data, o); } } },
    permissions: { contains: async () => true, request: async () => true, remove: async () => true },
    tabs: { create() {} }, runtime: { openOptionsPage() {} },
  };
  globalThis.window = { close() {} };
  // navigator ist in neueren Node-Versionen nur lesbar: über defineProperty ersetzen.
  const put = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  put("navigator", { platform: "Linux" });
  put("FormData", class { get() { return ""; } });
  put("confirm", () => true);
  const state = { calls: 0 };
  globalThis.fetch = async () => {
    state.calls++;
    await new Promise((r) => setTimeout(r, delayMs));
    return new Response(JSON.stringify({ status: "ok", version: "2.0.0" }), { status: 200 });
  };
  return { byId, state, known };
}

export const wait = (ms) => new Promise((r) => setTimeout(r, ms));
