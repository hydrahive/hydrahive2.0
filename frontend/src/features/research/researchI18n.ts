import i18n from "@/i18n"
import de from "@/i18n/locales/de/research.json"
import en from "@/i18n/locales/en/research.json"

/**
 * Texte des Fensters „Recherche-Quellen“ (Review-Welle 3, W3c).
 * Bewusst nicht in locales-de.ts: Sie kommen mit dem lazy geladenen Fenster-Chunk und
 * belasten das Start-Bundle nicht. Beim Import registriert (vor dem ersten Rendern);
 * bestehende Schlüssel (z. B. aus Modulen) werden nicht überschrieben.
 */
export const RESEARCH_NS = "research"

export function registerResearchTexts(): void {
  for (const [lng, bundle] of [["de", de], ["en", en]] as const) {
    if (!i18n.hasResourceBundle(lng, RESEARCH_NS)) i18n.addResourceBundle(lng, RESEARCH_NS, bundle, true, false)
  }
}

registerResearchTexts()
