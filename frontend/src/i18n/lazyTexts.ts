import i18n from "@/i18n"

type Bundle = Record<string, unknown>

/**
 * Texte eines lazy geladenen Fensters/Bereichs registrieren (Review-Welle 3, W3c).
 * Für Namespaces, die bewusst NICHT in locales-de.ts stehen, damit sie das Start-Bundle
 * nicht vergrößern: Das Modul, das sie braucht, ruft das beim Import auf (vor dem ersten
 * Rendern). Vorhandene Bundles (z. B. aus Modulen) bleiben unangetastet.
 */
export function registerLazyTexts(ns: string, bundles: { de: Bundle; en: Bundle }): void {
  for (const [lng, bundle] of Object.entries(bundles)) {
    if (!i18n.hasResourceBundle(lng, ns)) i18n.addResourceBundle(lng, ns, bundle, true, false)
  }
}
