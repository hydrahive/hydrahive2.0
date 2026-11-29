import i18n from "i18next"
import LanguageDetector from "i18next-browser-languagedetector"
import { initReactI18next } from "react-i18next"
import { moduleI18n } from "@/modules/index.generated"
import deCore from "./locales-de"

// Sprachen laden (Review 29.11.2026, Etappe B): Deutsch ist Fallback und kommt
// sofort mit. Die Kern-Texte anderer Sprachen (heute: Englisch) lädt
// ensureLanguage() erst, wenn die Sprache aktiv wird (Start mit gespeichertem
// "en", Sprachwechsel). Modul-Übersetzungen (moduleI18n) bleiben wie bisher
// sofort für beide Sprachen da.
type LangResources = Record<string, Record<string, unknown>>
interface ModuleI18nBundle { de?: Record<string, unknown>; en?: Record<string, unknown> }

const lazyCore: Record<string, () => Promise<{ default: LangResources }>> = {
  en: () => import("./locales-en") as Promise<{ default: LangResources }>,
}

// Modul-Bundles ersetzen gleichnamige Kern-Namespaces (wie bisher: Object.assign).
const mergedResources: { de: LangResources; en: LangResources } = {
  de: { ...(deCore as LangResources) },
  en: {},
}
for (const bundle of moduleI18n as ModuleI18nBundle[]) {
  if (bundle.de) Object.assign(mergedResources.de, bundle.de)
  if (bundle.en) Object.assign(mergedResources.en, bundle.en)
}

/** Sofort geladene Ressourcen. Englische Kern-Texte kommen erst über ensureLanguage(). */
export const resources = mergedResources

export const SUPPORTED_LANGUAGES = [
  { code: "de", label: "Deutsch", flag: "🇩🇪" },
  { code: "en", label: "English", flag: "🇬🇧" },
] as const

const loadedCore = new Set<string>(["de"])
const loadingCore = new Map<string, Promise<void>>()

/**
 * Lädt die Kern-Übersetzungen einer Sprache nach (einmalig). Bereits vorhandene
 * Schlüssel (Modul-Bundles, addResourceBundle aus Modulen) bleiben erhalten.
 */
export function ensureLanguage(lng: string | undefined): Promise<void> {
  const code = (lng ?? "").split("-")[0]
  const load = lazyCore[code]
  if (!load || loadedCore.has(code)) return Promise.resolve()
  let p = loadingCore.get(code)
  if (!p) {
    p = load()
      .then(({ default: core }) => {
        for (const [ns, bundle] of Object.entries(core)) i18n.addResourceBundle(code, ns, bundle, true, false)
        loadedCore.add(code)
      })
      .catch((err) => { console.error(`[i18n] Sprache ${code} nicht ladbar`, err) })
      .finally(() => { loadingCore.delete(code) })
    loadingCore.set(code, p)
  }
  return p
}

/** Sprache wechseln, erst nachdem ihre Texte geladen sind (kein Aufblitzen der Fallback-Sprache). */
export async function changeLanguage(code: string): Promise<void> {
  await ensureLanguage(code)
  await i18n.changeLanguage(code)
}

// Wechselt jemand die Sprache direkt über i18n.changeLanguage(), Texte nachladen.
// bindI18nStore "added" rendert danach neu.
i18n.on("languageChanged", (lng) => { void ensureLanguage(lng) })

const initPromise = i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: mergedResources,
    fallbackLng: "de",
    supportedLngs: SUPPORTED_LANGUAGES.map((l) => l.code),
    ns: ["common", "auth", "nav", "chat", "agents", "projects", "llm", "mcp", "system", "dashboard", "office", "help", "users", "profile", "errors", "plugins", "communication", "butler", "skills", "credentials", "buddy", "datamining", "memory", "analytics", "containers", "extensions", "federation", "federationMap", "streaming", "vms", "workspace", "zahnfee", "teamchat", "modules", "vault", "archive"],
    defaultNS: "common",
    interpolation: { escapeValue: false },
    react: { bindI18nStore: "added" },
    detection: {
      order: ["localStorage", "navigator"],
      caches: ["localStorage"],
      lookupLocalStorage: "hh2.lang",
    },
  })

/** Erfüllt, sobald i18n initialisiert und die aktive Sprache geladen ist. main.tsx rendert danach. */
export const i18nReady: Promise<void> = initPromise
  .then(() => ensureLanguage(i18n.resolvedLanguage ?? i18n.language))
  .catch((err) => { console.error("[i18n] Initialisierung fehlgeschlagen", err) })

export default i18n
