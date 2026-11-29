import { registerLazyTexts } from "@/i18n/lazyTexts"
import de from "@/i18n/locales/de/setup.json"
import en from "@/i18n/locales/en/setup.json"

/** Texte der ersten Einrichtung – kommen mit Startseite bzw. Assistent, nicht im Start-Bundle. */
export const SETUP_NS = "setup"

registerLazyTexts(SETUP_NS, { de, en })
