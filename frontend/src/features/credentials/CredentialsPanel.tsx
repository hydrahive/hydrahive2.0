import { useEffect, useState } from "react"
import { Key, Loader2, Plus } from "lucide-react"
import { useTranslation } from "react-i18next"
import { useAuthStore } from "@/features/auth/useAuthStore"
import { CockpitButton } from "@/features/cockpit/CockpitButton"
import { CredentialCockpitCard, UnboundBanner } from "@/features/cockpit/admin/CredentialCockpitCard"
import { credentialsApi } from "./api"
import { CredentialEditor } from "./CredentialEditor"
import { ExtensionCredentials } from "./ExtensionCredentials"
import type { Credential } from "./types"
import { countUnbound } from "./unbound"

type Tab = "http" | "extensions"

/**
 * Zugangsdaten – ein Code für beide Einstiege (Review-Welle 2, E2): Settings-Hub
 * „Meine Einstellungen → Zugangsdaten“ und das Fenster `?section=credentials`.
 * Eigene HTTP-Zugangsdaten für jeden (Backend require_auth); der Reiter „Extensions“
 * (System-Zugangsdaten) erscheint nur für Admins.
 */
export function CredentialsPanel() {
  const { t } = useTranslation("credentials")
  const isAdmin = useAuthStore((s) => s.role) === "admin"
  const [tab, setTab] = useState<Tab>("http")
  const [creds, setCreds] = useState<Credential[]>([])
  const [loading, setLoading] = useState(true)
  const [editor, setEditor] = useState<Credential | "new" | null>(null)

  async function reload() {
    setLoading(true)
    try { setCreds(await credentialsApi.list()) } catch { setCreds([]) } finally { setLoading(false) }
  }
  useEffect(() => { reload() }, [])

  const activeTab: Tab = isAdmin ? tab : "http"
  const tabClass = (on: boolean) => `-mb-px flex items-center gap-1.5 border-b-2 px-4 py-2 text-sm font-medium transition-colors ${
    on ? "border-violet-500 text-violet-300" : "border-transparent text-[#9aa7bc] hover:text-[#e8eef8]"
  }`

  return (
    <div className="space-y-4" data-credentials-panel="1">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm text-[#9aa7bc]">{t("subtitle")}</p>
        {activeTab === "http" && (
          <CockpitButton tone="primary" onClick={() => setEditor("new")} data-credentials-new="1">
            <Plus size={12} className="mr-1 inline" />{t("new")}
          </CockpitButton>
        )}
      </div>

      <div className="flex gap-2 border-b border-s-rand" role="tablist">
        <button type="button" role="tab" aria-selected={activeTab === "http"} onClick={() => setTab("http")} className={tabClass(activeTab === "http")}>
          <Key size={13} /> {t("tab_http")}
        </button>
        {isAdmin && (
          <button type="button" role="tab" aria-selected={activeTab === "extensions"} onClick={() => setTab("extensions")}
            className={tabClass(activeTab === "extensions")} data-credentials-admin-tab="1">
            {t("tab_extensions")}
          </button>
        )}
      </div>

      {activeTab === "extensions" && <ExtensionCredentials />}

      {activeTab === "http" && (
        <>
          <p className="rounded-[4px] border border-amber-500/15 bg-amber-500/[5%] px-3 py-2 text-[11px] text-amber-200/90">
            {t("security_note")}
          </p>

          <UnboundBanner count={countUnbound(creds)} />

          {loading ? (
            <div className="flex items-center justify-center py-16">
              <Loader2 size={20} className="animate-spin text-[#9aa7bc]" />
            </div>
          ) : creds.length === 0 ? (
            <p className="py-8 text-center text-xs text-[#9aa7bc]">{t("empty")}</p>
          ) : (
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
              {creds.map((c) => <CredentialCockpitCard key={c.name} credential={c} onOpen={() => setEditor(c)} />)}
            </div>
          )}
        </>
      )}

      {activeTab === "http" && editor && (
        <CredentialEditor
          credential={editor === "new" ? null : editor}
          onClose={() => setEditor(null)}
          onSaved={async () => { setEditor(null); await reload() }}
          onDeleted={async () => { setEditor(null); await reload() }}
        />
      )}
    </div>
  )
}
