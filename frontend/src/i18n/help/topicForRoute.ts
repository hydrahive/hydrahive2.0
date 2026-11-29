import type { HelpTopic } from "./loader"

/**
 * Welches Hilfe-Thema die Topbar-Hilfe öffnet (Review-Welle 2, E6: nur noch die Topbar-Hilfe,
 * keine Seiten-Knöpfe). Reihenfolge:
 *   1. offenes Bereichsfenster (`?section=<id>`) – z. B. vms, mcp, llm, plugins …
 *   2. Pfad der Seite (längster passender Präfix) – Kern-Seiten wie /butler, /memory
 *   3. Modul-Seite: `/<modul-id>` → gleichnamiges Modul-Thema (Module bringen <id>.md mit)
 *   4. Vorgabe des Cockpits (CockpitTopbar `active`), sonst „onboarding“
 *
 * Nur Themen mit eigenem Artikel (i18n/help/<lang>/<thema>.md): Module → „extensions“ (erklärt Modul vs.
 * Extension), Werkstatt → „chat“, Globale Einstellungen → „admin“ (Abschnitt Einstellungen),
 * „Meine Einstellungen“ → „onboarding“. Der Test prüft, dass jedes Ziel einen Artikel hat.
 */
const SECTION_TOPIC: Record<string, HelpTopic> = {
  users: "users", modules: "extensions", plugins: "plugins", credentials: "credentials", mcp: "mcp",
  llm: "llm", extensions: "extensions", system: "system", "system-settings": "admin",
  containers: "containers", vms: "vms", nodes: "nodes", jobs: "jobs", "scheduled-tasks": "butler",
  access: "access", archive: "archive", federation: "federation", zahnfee: "zahnfee", "agent-rights": "access",
}

const PATH_TOPIC: [string, HelpTopic][] = [
  ["/settings/agents", "agents"], ["/settings/projects", "projects"], ["/settings/credentials", "credentials"],
  ["/settings/communication", "communication"], ["/settings", "onboarding"],
  ["/dashboard", "dashboard"], ["/buddy", "buddy"], ["/werkstatt", "chat"], ["/projects", "projects"],
  ["/communication", "communication"], ["/teamchat", "teamchat"], ["/butler", "butler"], ["/skills", "skills"],
  ["/streaming", "streaming"], ["/datamining", "datamining"], ["/memory", "memory"], ["/vault", "vault"],
  ["/admin", "system"], ["/containers", "containers"], ["/analytics", "dashboard"], ["/office", "dashboard"],
  ["/help", "onboarding"], ["/start", "onboarding"],
  // Alte Adressen der Fenster (falls jemand ohne section auf ihnen landet)
  ["/vms", "vms"], ["/mcp", "mcp"], ["/llm", "llm"], ["/plugins", "plugins"], ["/extensions", "extensions"],
  ["/credentials", "credentials"], ["/zahnfee", "zahnfee"], ["/federation", "federation"], ["/system", "system"],
  ["/users", "users"], ["/modules", "extensions"],
]

const startsPath = (pathname: string, base: string) => pathname === base || pathname.startsWith(`${base}/`)

export function helpTopicFor(
  pathname: string,
  section: string | null,
  fallback: HelpTopic = "onboarding",
  knownTopics?: (topic: string) => boolean,
): HelpTopic {
  if (section && Object.hasOwn(SECTION_TOPIC, section)) return SECTION_TOPIC[section]
  let best: [string, HelpTopic] | null = null
  for (const entry of PATH_TOPIC) if (startsPath(pathname, entry[0]) && (!best || entry[0].length > best[0].length)) best = entry
  if (best) return best[1]
  const first = pathname.split("/")[1] ?? ""
  if (first && /^[a-z0-9][a-z0-9_-]*$/.test(first) && knownTopics?.(first)) return first
  return fallback
}
