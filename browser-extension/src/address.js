// Prüft und vereinheitlicht Server-Adressen.
//
// Regeln (Plan Aufgabe 5, Spec F7): nur https://, außer zu privaten Adressen
// (localhost, 127/8, 10/8, 172.16/12, 192.168/16, 100.64/10, *.ts.net, *.local).
// Dort ist http:// erlaubt, wird aber als "insecure" gekennzeichnet.

const SCHEME_RE = /^([a-z][a-z0-9+.-]*):\/\//i;

function isPrivateIPv4(host) {
  const m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(host);
  if (!m) return false;
  const [a, b, c, d] = m.slice(1).map(Number);
  if ([a, b, c, d].some((n) => n > 255)) return false;
  return (
    a === 127 ||
    a === 10 ||
    (a === 172 && b >= 16 && b <= 31) ||
    (a === 192 && b === 168) ||
    (a === 100 && b >= 64 && b <= 127)
  );
}

export function isPrivateHost(hostname) {
  const host = hostname.toLowerCase().replace(/\.$/, "");
  if (host === "localhost" || host === "[::1]") return true;
  if (isPrivateIPv4(host)) return true;
  return host.endsWith(".ts.net") || host.endsWith(".local");
}

export function normalize(input) {
  if (input === undefined || input === null) return { ok: false, reason: "empty" };
  if (typeof input !== "string") return { ok: false, reason: "invalid" };
  const text = input.trim();
  if (text === "") return { ok: false, reason: "empty" };

  const schemeMatch = SCHEME_RE.exec(text);
  if (schemeMatch) {
    const scheme = schemeMatch[1].toLowerCase();
    if (scheme !== "http" && scheme !== "https") return { ok: false, reason: "scheme" };
  }
  const withScheme = schemeMatch ? text : `https://${text}`;

  let url;
  try {
    url = new URL(withScheme);
  } catch {
    return { ok: false, reason: "invalid" };
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    return { ok: false, reason: "invalid" };
  }
  if (url.hostname === "" || url.username !== "" || url.password !== "") {
    return { ok: false, reason: "invalid" };
  }

  if (url.protocol === "http:") {
    if (!isPrivateHost(url.hostname)) return { ok: false, reason: "plain_http_public" };
    return { ok: true, origin: url.origin, insecure: true };
  }
  return { ok: true, origin: url.origin, insecure: false };
}
