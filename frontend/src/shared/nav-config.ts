import { BrainCircuit,
  BookOpen, Bot, Box, Building2, Film, FolderKanban, Globe, HardDrive, Heart, LayoutDashboard,
  MessageCircle, MessageSquare, MessagesSquare, MoonStar, Pickaxe, Puzzle, Server, Shield, Sparkles, Workflow,
} from "lucide-react"
import type { LucideIcon } from "lucide-react"
import { moduleNav, moduleNavOwners } from "@/modules/index.generated"
import { moduleIcon } from "@/shared/module-icon"
import { pathAllowed } from "@/features/access/navAccess"
import { overlayPathVisible } from "@/features/overlays/overlayAccess"
import type { MyAccess } from "@/features/access/types"

export interface NavGroup {
  key: string
  labelKey: string
}

interface ModuleNavEntry {
  path: string
  icon: string
  labelKey: string
  group?: string
  roles?: ("admin" | "user")[]
  /** true = Modul ist ein Cockpit-Modul: eigener Reiter im Cockpit-Top-Menü,
   *  Seite läuft im bare Cockpit-Chrome statt im Theme-Layout. */
  cockpit?: boolean
  /** true = Modul zusätzlich als Link im oberen Quicklink-Menü anzeigen. */
  topnav?: boolean
  /** Bereich der Startseite/Bereichs-Leiste (docs/specs/startdesktop.md), z. B. "medien". */
  area?: string
}

export interface NavItem {
  path: string
  icon: LucideIcon
  labelKey: string
  group: string
  roles?: ("admin" | "user")[]
  cockpit?: boolean
  topnav?: boolean
  /** Bereich der Startseite/Bereichs-Leiste; hat Vorrang vor der Kern-Tabelle (startdesk/areas.ts). */
  area?: string
  /** Modul-ID bei Modul-Einträgen – für den Anzeigenamen (navLabel) aus dem Modul-Namensraum. */
  moduleId?: string
}

export const NAV_GROUPS: NavGroup[] = [
  { key: "overview",       labelKey: "groupOverview" },
  { key: "working",        labelKey: "groupWorking" },
  { key: "automation",     labelKey: "groupAutomation" },
  { key: "infrastructure", labelKey: "groupInfrastructure" },
  { key: "settings",       labelKey: "groupSettings" },
]

export const NAV_ITEMS: NavItem[] = [
  // Überblick
  { path: "/dashboard",   icon: LayoutDashboard, labelKey: "dashboard",   group: "overview" },
  { path: "/office",      icon: Building2,       labelKey: "office",      group: "overview" },
  // Cockpits
  { path: "/projects",    icon: FolderKanban,    labelKey: "projects",    group: "working" },
  { path: "/buddy",       icon: Heart,           labelKey: "buddy",       group: "working" },
  { path: "/media",       icon: Film,            labelKey: "media",       group: "working" },
  { path: "/vault",       icon: Shield,          labelKey: "vault",       group: "working" },
  { path: "/admin",       icon: Server,          labelKey: "admin",       group: "working", roles: ["admin"] },
  // Alte Arbeitsbereiche bleiben erreichbar, verschwinden aber aus den Quicklinks.
  { path: "/werkstatt",   icon: MessageSquare,   labelKey: "werkstatt",   group: "working" },
  { path: "/settings/agents",   icon: Bot,          labelKey: "agents",   group: "working" },
  { path: "/settings/projects", icon: FolderKanban, labelKey: "projectSettings", group: "working" },
  { path: "/communication", icon: MessageCircle, labelKey: "communication", group: "working" },
  { path: "/teamchat",    icon: MessagesSquare,  labelKey: "teamchat",    group: "working" },
  // Automatisierung
  { path: "/butler",      icon: Workflow,        labelKey: "butler",      group: "automation" },
  { path: "/zahnfee",     icon: MoonStar,        labelKey: "zahnfee",     group: "automation" },
  { path: "/skills",      icon: Sparkles,        labelKey: "skills",      group: "automation" },
  { path: "/mcp",         icon: Server,          labelKey: "mcp",         group: "automation" },
  { path: "/plugins",     icon: Puzzle,          labelKey: "plugins",     group: "automation" },
  // Infrastruktur
  { path: "/vms",         icon: HardDrive,       labelKey: "vms",         group: "infrastructure" },
  { path: "/containers",  icon: Box,             labelKey: "containers",  group: "infrastructure" },
  { path: "/federation",  icon: Globe,           labelKey: "federation",  group: "infrastructure" },
  { path: "/streaming",   icon: Film,            labelKey: "streaming",   group: "infrastructure" },
  { path: "/datamining",  icon: Pickaxe,         labelKey: "datamining",  group: "infrastructure" },
  // Gedächtnis = Auswertung (kein Setting) → bei den Infrastruktur-/Analyse-Tools.
  { path: "/memory",      icon: BrainCircuit,    labelKey: "memory",      group: "infrastructure" },

  // Einstellungen: LLM/Credentials/Extensions/Module/Benutzer/System sind jetzt
  // alle gebündelt im zentralen Settings-Hub (Zahnrad → /settings) erreichbar,
  // daher hier KEINE Einzeleinträge mehr. Nur Hilfe bleibt.
  { path: "/help",        icon: BookOpen,        labelKey: "help",        group: "settings" },
]

export const QUICK_LINK_PATHS = ["/projects", "/buddy", "/media", "/vault", "/admin"]

// LAZY auswerten (Funktion statt top-level const): moduleNav stammt aus
// index.generated, das über CockpitTopbar → nav-config einen Import-Zyklus bildet.
// Eine eager map() beim Modul-Import liefe, bevor moduleNav initialisiert ist
// (undefined.map → Boot-Crash). Zur Render-Zeit ist das Live-Binding gefüllt.
function moduleNavItems(): NavItem[] {
  return (moduleNav as ModuleNavEntry[]).map((n) => ({
    path: n.path,
    icon: moduleIcon(n.icon),
    labelKey: n.labelKey,
    group: n.group ?? "working",
    roles: n.roles,
    cockpit: n.cockpit,
    topnav: n.topnav,
    area: n.area,
    moduleId: moduleNavOwners[n.path],
  }))
}

/** Cockpit-Module (nav mit cockpit:true). Basis für dynamische Cockpit-Reiter
 *  im Top-Menü und für die bare-Chrome-Erkennung in Layout.tsx. Lazy — siehe oben. */
export function cockpitModuleItems(): NavItem[] {
  return moduleNavItems().filter((i) => i.cockpit)
}

/** Module marked for the global quick-link/header navigation. These links must
 *  also be available in the bare CockpitTopbar, whose core tabs are otherwise
 *  separate from the theme layout navigation. */
export function moduleTopnavItems(): NavItem[] {
  return moduleNavItems().filter((i) => i.topnav)
}

/**
 * Für diesen Nutzer sichtbare Einträge – jeder Pfad genau einmal (Kern vor Modul).
 * Pfade, die ein Bereichsfenster öffnen (OVERLAY_ACCESS[*].legacyPaths, z. B. /vms, /llm,
 * /plugins), folgen dessen Freigabe (overlayAllowed) statt der Rolle (Review-Welle 2, N5);
 * alle anderen wie bisher Rolle + pathAllowed (Modul-/Kern-Freigaben).
 */
export function visibleItems(role: string | null, access: MyAccess | null = null): NavItem[] {
  const seen = new Set<string>()
  const out: NavItem[] = []
  for (const i of [...NAV_ITEMS, ...moduleNavItems()]) {
    if (seen.has(i.path)) continue
    const overlay = overlayPathVisible(i.path, role, access)
    const ok = overlay ?? (
      (!i.roles || i.roles.length === 0 || (role !== null && i.roles.includes(role as "admin" | "user")))
      && pathAllowed(i.path, access, moduleNavOwners)
    )
    if (!ok) continue
    seen.add(i.path)
    out.push(i)
  }
  return out
}
