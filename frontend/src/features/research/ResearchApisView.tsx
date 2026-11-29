import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { CATEGORY_ORDER, researchApi, type ResearchApiPublic, type ResearchTestResult } from "./api"
import { RESEARCH_NS } from "./researchI18n"

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e))

function ApiCard({ api, onChange }: { api: ResearchApiPublic; onChange: (a: ResearchApiPublic) => void }) {
  const { t } = useTranslation(RESEARCH_NS)
  const [keyInput, setKeyInput] = useState("")
  const [busy, setBusy] = useState(false)
  const [test, setTest] = useState<ResearchTestResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function run(fn: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await fn()
    } catch (e) {
      setError(t("save_error", { error: errText(e) }))
    } finally {
      setBusy(false)
    }
  }

  const toggle = () => run(async () => onChange(await researchApi.update(api.id, { enabled: !api.enabled })))
  const saveKey = () => run(async () => {
    if (!keyInput.trim()) return
    onChange(await researchApi.update(api.id, { key: keyInput.trim() }))
    setKeyInput("")
  })
  const runTest = () => run(async () => {
    setTest(null)
    setTest(await researchApi.test(api.id))
  })

  const showKeyField = api.auth_type !== "none"
  const placeholder = api.has_key ? t("key_placeholder_set")
    : api.auth_type === "bearer" ? t("key_placeholder_token") : t("key_placeholder_key")

  return (
    <div data-research-api={api.id} className="flex flex-col gap-2 rounded-[4px] border border-s-rand bg-s-innen p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-bold text-[#e8eef8]">{api.name}</span>
            {api.needs_key && !api.has_key && (
              <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300">{t("key_needed")}</span>
            )}
            {api.has_key && (
              <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] text-emerald-300">{t("key_set")}</span>
            )}
          </div>
          <p className="mt-0.5 text-xs text-[#9aa7bc]">{api.description}</p>
          {api.rate_limit && <p className="mt-0.5 text-[10px] text-[#9aa7bc]">{api.rate_limit}</p>}
        </div>
        <label className="flex shrink-0 cursor-pointer items-center gap-2">
          <input type="checkbox" checked={api.enabled} disabled={busy} onChange={() => void toggle()}
            className="accent-rose-500" />
          <span className="text-xs text-[#9aa7bc]">{api.enabled ? t("enabled") : t("disabled")}</span>
        </label>
      </div>

      {showKeyField && (
        <div className="flex items-center gap-2">
          <input type="password" value={keyInput} onChange={(e) => setKeyInput(e.target.value)}
            placeholder={placeholder} aria-label={placeholder}
            className="flex-1 rounded border border-s-rand bg-black/30 px-2 py-1 text-xs text-[#e8eef8]" />
          <button type="button" onClick={() => void saveKey()} disabled={busy || !keyInput.trim()}
            className="rounded bg-rose-500/15 px-2 py-1 text-xs text-rose-300 disabled:opacity-40">
            {t("save")}
          </button>
        </div>
      )}

      <div className="flex items-center gap-3 text-[11px]">
        {api.docs_url && (
          <a href={api.docs_url} target="_blank" rel="noreferrer" className="text-sky-400 hover:underline">{t("docs")}</a>
        )}
        <button type="button" onClick={() => void runTest()} disabled={busy} className="text-[#9aa7bc] hover:text-[#e8eef8]">
          {t("test")}
        </button>
        {test && (
          <span className={test.ok ? "text-emerald-400" : "text-rose-400"}>
            {test.ok ? t("test_ok", { status: test.status }) : t("test_failed", { error: test.error ?? test.status })}
          </span>
        )}
      </div>
      {error && <p data-research-error="1" className="text-[11px] text-rose-400">{error}</p>}
    </div>
  )
}

interface ListProps {
  /** null = lädt noch. */
  apis: ResearchApiPublic[] | null
  /** Fehlertext beim Laden, sonst null. */
  error: string | null
  onChange: (a: ResearchApiPublic) => void
}

/** Darstellung ohne Laden (testbar): Ladezustand, Fehler, leer oder Quellen nach Kategorie. */
export function ResearchApisList({ apis, error, onChange }: ListProps) {
  const { t } = useTranslation(RESEARCH_NS)
  if (error) return <p data-research-load-error="1" className="text-sm text-rose-400">{t("load_error", { error })}</p>
  if (apis === null) return <div data-research-loading="1" className="h-48 animate-pulse rounded-[4px] bg-s-innen" />
  if (apis.length === 0) return <p className="text-sm text-[#9aa7bc]">{t("empty")}</p>

  return (
    <div className="flex flex-col gap-6">
      {CATEGORY_ORDER.map((cat) => {
        const inCat = apis.filter((a) => a.category === cat)
        if (inCat.length === 0) return null
        return (
          <section key={cat} data-research-category={cat}>
            <p className="mb-2 text-[11px] font-bold uppercase tracking-widest text-[#9aa7bc]">{t(`categories.${cat}`)}</p>
            <div className="grid gap-3 sm:grid-cols-2">
              {inCat.map((a) => <ApiCard key={a.id} api={a} onChange={onChange} />)}
            </div>
          </section>
        )
      })}
    </div>
  )
}

/** Recherche-Quellen laden und pflegen (Inhalt des Fensters `research-apis`). */
export function ResearchApisView() {
  const [apis, setApis] = useState<ResearchApiPublic[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    researchApi.list()
      .then((r) => setApis(r.apis))
      .catch((e: unknown) => setError(errText(e)))
  }, [])

  const patch = (updated: ResearchApiPublic) =>
    setApis((prev) => prev?.map((a) => (a.id === updated.id ? updated : a)) ?? null)

  return <ResearchApisList apis={apis} error={error} onChange={patch} />
}
