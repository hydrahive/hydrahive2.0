/**
 * Alte Adressen des Einstellungs-Hubs für Admin-Dinge (/settings/<gruppe>).
 * Diese Einstellungen haben ihr einziges Zuhause im Admin-Cockpit
 * (docs/plans/meine-einstellungen.md); Lesezeichen und alte Links landen dort.
 */
export const ADMIN_GROUP_TARGET: Record<string, string> = {
  modules: "/admin?section=modules",
  plugins: "/admin?section=plugins",
  extensions: "/admin?section=extensions",
  mcp: "/admin?section=mcp",
  llm: "/admin?section=llm",
  federation: "/admin?section=federation",
  connections: "/admin?section=system",
  system: "/admin?section=system",
  settings_values: "/admin?section=system-settings",
  users: "/admin?section=users",
  zahnfee: "/admin?section=zahnfee",
}

/**
 * Arbeitswerkzeuge, die früher auch im Hub standen (Review-Welle 2, E5): Skills und Butler
 * gibt es nur noch unter „Arbeiten mit Agenten“ auf ihrer eigenen Seite.
 */
export const WORK_TOOL_TARGET: Record<string, string> = {
  skills: "/skills",
  butler: "/butler",
}

/** Neues Zuhause (Admin-Cockpit bzw. Werkzeug-Seite) oder null, wenn die Gruppe in „Meine Einstellungen“ bleibt. */
export function legacyTarget(groupId: string | undefined): string | null {
  if (!groupId) return null
  if (Object.hasOwn(ADMIN_GROUP_TARGET, groupId)) return ADMIN_GROUP_TARGET[groupId]
  if (Object.hasOwn(WORK_TOOL_TARGET, groupId)) return WORK_TOOL_TARGET[groupId]
  return null
}
