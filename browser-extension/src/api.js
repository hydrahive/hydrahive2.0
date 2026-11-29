// Kopplung mit einem HydraHive-Server (POST /api/browser/pair).
//
// Sicherheit:
// - Code und Schlüssel stehen nie in einer URL, nie in Fehlertexten, werden nie geloggt.
// - Der Schlüssel geht nur im Header "Authorization: Bearer" über die Leitung.
// - Adressen werden vor jeder Anfrage geprüft: http nur zu privaten Adressen (Spec F7/B9c).
// - Keine Cookies (credentials: "omit"), keine Weiterleitungen (redirect: "error").

import { normalize } from "./address.js";

export const DEFAULT_TIMEOUT_MS = 5000;

export class ApiError extends Error {
  constructor(code) {
    super(code);
    this.name = "ApiError";
    this.code = code;
  }
}

// Gibt den geprüften origin zurück oder wirft invalid_address.
// Verlangt eine bereits normalisierte Adresse (nur origin, kein Pfad).
export function checkedOrigin(origin) {
  const r = normalize(origin);
  if (!r.ok || r.origin !== origin) throw new ApiError("invalid_address");
  return r.origin;
}

// fetch mit Zeitlimit; der Timer läuft, bis der Body gelesen ist.
// Gibt {status, body} zurück (body = geparstes JSON oder undefined bei ungültigem Body).
// Netzfehler und Zeitüberschreitung → ApiError("unreachable").
export async function requestJson(url, init, fetchImpl = globalThis.fetch, timeoutMs = DEFAULT_TIMEOUT_MS) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    let response;
    try {
      response = await fetchImpl(url, {
        ...init,
        credentials: "omit",
        redirect: "error",
        signal: controller.signal,
      });
    } catch {
      throw new ApiError("unreachable");
    }
    let body;
    try {
      body = await response.json();
    } catch (e) {
      if (controller.signal.aborted) throw new ApiError("unreachable");
      body = undefined;
    }
    return { status: response.status, body };
  } finally {
    clearTimeout(timer);
  }
}

const nonEmpty = (v) => typeof v === "string" && v !== "";

export async function pair(origin, code, deviceName, fetchImpl = globalThis.fetch, { timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
  const safeOrigin = checkedOrigin(origin);
  const cleanCode = typeof code === "string" ? code.trim() : "";
  if (cleanCode === "") throw new ApiError("code_invalid");
  const cleanName = typeof deviceName === "string" ? deviceName.trim().slice(0, 64) : "";
  if (cleanName === "") throw new ApiError("invalid");

  const { status, body } = await requestJson(
    `${safeOrigin}/api/browser/pair`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ code: cleanCode, device_name: cleanName }),
    },
    fetchImpl,
    timeoutMs,
  );

  if (status === 401) throw new ApiError("code_invalid");
  if (status === 429) throw new ApiError("rate_limited");
  if (status === 404) throw new ApiError("server_too_old");
  if (status !== 200) throw new ApiError("server_error");
  if (!body || !nonEmpty(body.key) || !nonEmpty(body.key_id)) throw new ApiError("server_error");
  return {
    key: body.key,
    keyId: body.key_id,
    username: typeof body.username === "string" ? body.username : "",
  };
}
