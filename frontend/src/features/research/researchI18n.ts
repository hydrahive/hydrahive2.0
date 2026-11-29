import { registerLazyTexts } from "@/i18n/lazyTexts"
import de from "@/i18n/locales/de/research.json"
import en from "@/i18n/locales/en/research.json"

/** Texte des Fensters „Recherche-Quellen“ – kommen mit dem Fenster-Chunk, nicht im Start-Bundle. */
export const RESEARCH_NS = "research"

registerLazyTexts(RESEARCH_NS, { de, en })
