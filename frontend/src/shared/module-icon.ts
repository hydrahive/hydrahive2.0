import { Boxes, type LucideIcon, type LucideProps } from "lucide-react"
import { createElement, forwardRef, useEffect, useState } from "react"

/**
 * Löst einen lucide-Iconnamen (PascalCase, z. B. "MousePointerClick") zur Laufzeit
 * in eine Icon-Komponente auf.
 *
 * Früher: `import * as Icons from "lucide-react"` → alle ~1.950 Icons (≈160 kB gzip)
 * im Start-Bundle. Jetzt (Review 29.11.2026, Etappe B2): Das Icon wird erst beim
 * ersten Rendern über lucides offizielle `dynamicIconImports`-Tabelle nachgeladen
 * (je Icon ein kleiner Chunk). Auch die Tabelle selbst lädt erst dann.
 *
 * Die API bleibt synchron, weil Module sie so nutzen (Manifest-Icons in der
 * Navigation; blueprint, boardgames, homeassistant, minigames mit Namen aus ihrem
 * Code). moduleIcon() gibt sofort eine Komponente zurück. Bis das Icon da ist,
 * zeigt sie Boxes. Unbekannte Namen bleiben wie bisher bei Boxes.
 * Je Name gibt es genau eine Komponente (Cache), damit React nicht neu mountet.
 */

type Loader = () => Promise<{ default: LucideIcon }>

let tablePromise: Promise<Map<string, Loader>> | null = null

/** PascalCase-Name → Loader. Schlüssel aus den kebab-case-Keys der lucide-Tabelle. */
function iconTable(): Promise<Map<string, Loader>> {
  tablePromise ??= import("lucide-react/dynamic").then(({ dynamicIconImports }) => {
    const map = new Map<string, Loader>()
    for (const [kebab, load] of Object.entries(dynamicIconImports)) {
      const pascal = kebab.split("-").map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join("")
      map.set(pascal, load as unknown as Loader)
    }
    return map
  })
  return tablePromise
}

const loaded = new Map<string, LucideIcon | null>()
const pending = new Map<string, Promise<LucideIcon | null>>()

/** Lädt das Icon zu `name`; null, wenn lucide den Namen nicht kennt. */
export function loadModuleIcon(name: string): Promise<LucideIcon | null> {
  if (loaded.has(name)) return Promise.resolve(loaded.get(name) ?? null)
  let p = pending.get(name)
  if (!p) {
    p = iconTable()
      // Wie früher bei `Icons[name]` gelten auch die Exportformen "XxxIcon" und "LucideXxx".
      .then((table) => table.get(name) ?? table.get(name.replace(/Icon$/, "")) ?? table.get(name.replace(/^Lucide/, "")))
      .then((load) => (load ? load().then((m) => m.default) : null))
      .catch(() => null)
      .then((icon) => {
        loaded.set(name, icon)
        pending.delete(name)
        return icon
      })
    pending.set(name, p)
  }
  return p
}

const components = new Map<string, LucideIcon>()

export function moduleIcon(name: string): LucideIcon {
  if (!name) return Boxes
  const cached = components.get(name)
  if (cached) return cached

  const LazyIcon = forwardRef<SVGSVGElement, Omit<LucideProps, "ref">>(function LazyIcon(props, ref) {
    const [icon, setIcon] = useState<LucideIcon | null | undefined>(() => loaded.get(name))
    useEffect(() => {
      if (icon !== undefined) return
      let alive = true
      void loadModuleIcon(name).then((i) => { if (alive) setIcon(i) })
      return () => { alive = false }
    }, [icon])
    return createElement(icon ?? Boxes, { ...props, ref })
  })
  LazyIcon.displayName = `ModuleIcon(${name})`
  components.set(name, LazyIcon)
  return LazyIcon
}
