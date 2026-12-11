// Testseite eines Projekts öffnen (ziele/testbetrieb-projektagenten.md E2, vorher projekt-testumgebung.md §4 E1c).
// Die Durchreiche läuft auf einem eigenen Port desselben Rechners (installer/lib/nginx-project-preview.sh), Standard
// 8445 – per Admin-Einstellung änderbar (z. B. hinter Cloudflare, das 8445 nicht durchreicht). Der Name kommt aus der
// aktuellen Adresse – so passt es für localhost (WSL), Heimnetz und Tailnet ohne festen Host.
export const DEFAULT_PREVIEW_PROXY_PORT = 8445
/** @deprecated Named-Export für Bestandscode; Port kommt jetzt aus dem Status (preview_proxy_port). */
export const PREVIEW_PROXY_PORT = DEFAULT_PREVIEW_PROXY_PORT

// Widerruf (E2, T07): die auth_request-Prüfung merkt sich ein Ergebnis bis zu 20s (installer/lib/
// nginx-project-preview.sh, proxy_cache_valid 200 20s). Entzieht ein Admin die Mitgliedschaft, wirkt das spätestens
// nach dieser Frist – verweigerte Antworten (401/403) sind nur 1s gecacht, laufende Zugriffe also fast sofort weg.
export const REVOKE_CACHE_SECONDS = 20

export function previewLoginUrl(hostname: string, ticket: string, proxyPort: number = DEFAULT_PREVIEW_PROXY_PORT): string {
  return `https://${hostname}:${proxyPort}/__hh_preview_login?t=${encodeURIComponent(ticket)}`
}

interface TabLike { opener: unknown; location: { replace: (url: string) => void }; close: () => void }
type OpenFn = (url: string, target: string) => TabLike | null

/**
 * Popup-Blocker: Chromium und Firefox erlauben window.open nur synchron im Klick. Darum den Tab SOFORT leer öffnen,
 * dann das Ticket holen und erst danach die Adresse setzen. „noopener“ geht dabei nicht als Option (window.open gäbe
 * dann null zurück und der Tab ließe sich nicht mehr lenken) – stattdessen opener von Hand kappen, bevor die fremde
 * Seite lädt. Schlägt das Ticket fehl, wird der leere Tab wieder geschlossen und der Fehler weitergegeben.
 */
export async function openPreviewTab(open: OpenFn, getTicket: () => Promise<{ ticket: string }>,
  hostname: string, proxyPort: number = DEFAULT_PREVIEW_PROXY_PORT): Promise<boolean> {
  const tab = open("about:blank", "_blank")
  if (!tab) return false                                   // Popup trotzdem blockiert → Oberfläche zeigt Hinweis
  try {
    const { ticket } = await getTicket()
    tab.opener = null
    tab.location.replace(previewLoginUrl(hostname, ticket, proxyPort))
    return true
  } catch (e) {
    tab.close()
    throw e
  }
}
