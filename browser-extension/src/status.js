// Status eines Servers: online | unreachable | too_old | unpaired | revoked.
//
// Wichtig (Review-Fokus 4): NUR eine 401-Antwort heißt "widerrufen". Netzfehler,
// Zeitüberschreitung, 5xx und alles Unerwartete heißen "nicht erreichbar" – sonst
// würde eine kurze Funkstörung eine Kopplung scheinbar zerstören.

import { DEFAULT_TIMEOUT_MS, checkedOrigin, requestJson } from "./api.js";

const str = (v) => (typeof v === "string" && v !== "" ? v : undefined);

export async function check(server, fetchImpl = globalThis.fetch, { timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
  try {
    // Prüft auch: http nur zu privaten Adressen. Sonst geht nichts raus, auch kein Schlüssel.
    const origin = checkedOrigin(server.origin);
    const keyed = typeof server.key === "string" && server.key !== "";

    if (!keyed) {
      const { status, body } = await requestJson(
        `${origin}/api/health`,
        { method: "GET", headers: { Accept: "application/json" } },
        fetchImpl,
        timeoutMs,
      );
      if (status !== 200 || !body || typeof body !== "object") return { state: "unreachable" };
      const version = str(body.version);
      return version ? { state: "unpaired", version } : { state: "unpaired" };
    }

    const { status, body } = await requestJson(
      `${origin}/api/browser/status`,
      { method: "GET", headers: { Accept: "application/json", Authorization: `Bearer ${server.key}` } },
      fetchImpl,
      timeoutMs,
    );
    if (status === 401) return { state: "revoked" };
    if (status === 404) return { state: "too_old" };
    if (status !== 200 || !body || typeof body !== "object") return { state: "unreachable" };
    const result = { state: "online" };
    const version = str(body.version);
    const username = str(body.username);
    if (version) result.version = version;
    if (username) result.username = username;
    return result;
  } catch {
    // Jeder Fehler (Netz, Zeitlimit, ungültige Adresse) ist "nicht erreichbar", nie "widerrufen".
    return { state: "unreachable" };
  }
}
