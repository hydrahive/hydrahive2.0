// Alle Texte der Oberfläche (Deutsch) an einem Ort.

export const STATUS_STATES = ["online", "unreachable", "too_old", "unpaired", "revoked"];

const STATUS_TEXT = {
  online: "Erreichbar",
  unreachable: "Nicht erreichbar",
  too_old: "Server zu alt (kennt die Erweiterung noch nicht)",
  unpaired: "Nicht gekoppelt",
  revoked: "Kopplung widerrufen – bitte neu koppeln",
};

const ERROR_TEXT = {
  code_invalid: "Der Code ist ungültig, abgelaufen oder schon benutzt. Im Cockpit unter Profil einen neuen erzeugen.",
  rate_limited: "Zu viele Versuche. Bitte eine Minute warten.",
  server_too_old: "Dieser Server ist zu alt und kennt die Erweiterung noch nicht. Bitte zuerst den Server aktualisieren.",
  unreachable: "Der Server ist nicht erreichbar.",
  server_error: "Der Server hat unerwartet geantwortet.",
  invalid_address: "Diese Adresse ist nicht erlaubt (http nur im privaten Netz, sonst https).",
  invalid: "Die Eingabe ist ungültig.",
  duplicate: "Diesen Server gibt es schon in der Liste.",
  not_found: "Der Server ist nicht mehr in der Liste.",
  stale: "Die Adresse wurde während des Koppelns geändert. Aus Sicherheitsgründen wurde nichts gespeichert – bitte noch einmal koppeln.",
  permission_denied: "Ohne die Browser-Berechtigung für diesen Server geht es nicht.",
  empty: "Bitte eine Adresse eingeben.",
  scheme: "Nur http:// oder https:// ist erlaubt.",
  plain_http_public: "Unverschlüsseltes http:// ist nur im privaten Netz erlaubt (localhost, 192.168.x.x, 10.x.x.x, Tailscale). Bitte https:// verwenden.",
};

const FALLBACK_ERROR = "Das hat nicht geklappt.";

export function statusText(state) {
  return STATUS_TEXT[state] ?? STATUS_TEXT.unreachable;
}

export function errorText(code) {
  return ERROR_TEXT[code] ?? FALLBACK_ERROR;
}

export function defaultDeviceName(nav) {
  const platform = nav?.userAgentData?.platform || nav?.platform || "";
  const name = platform ? `Chrome auf ${platform}` : "Chrome";
  return name.slice(0, 64);
}

// Koppel-Formular: ohne Schlüssel immer; mit Schlüssel nur, wenn der Server ihn widerrufen hat (Neu-Koppeln).
export function pairFormVisible(hasKey, state) {
  return !hasKey || state === "revoked";
}

// Rückmeldung beim „Neu prüfen“: der Knopf zeigt, dass er arbeitet, und danach steht die Uhrzeit der letzten Prüfung da.
export function refreshLabel(busy) {
  return busy ? "Wird geprüft …" : "Neu prüfen";
}

export function checkedAtText(date) {
  if (!(date instanceof Date) || Number.isNaN(date.getTime())) return "";
  const two = (n) => String(n).padStart(2, "0");
  return `Geprüft um ${two(date.getHours())}:${two(date.getMinutes())}:${two(date.getSeconds())}`;
}

// Wenn die Prüfung gar nicht erst laufen konnte (z. B. Speicher nicht lesbar): ehrlich sagen, statt eine alte Uhrzeit stehen zu lassen.
export const CHECK_FAILED_TEXT = "Prüfung fehlgeschlagen";
