import { useCallback, useEffect, useState } from "react"
import { Plus, PlugZap } from "lucide-react"
import { useTranslation } from "react-i18next"
import { AdminAction, AdminConfirmDialog, AdminFeedback, AdminPanel } from "@/features/cockpit/admin/ui"
import { browserApi, type BrowserKey, type PairingCode } from "./api"
import { BrowserKeyList } from "./BrowserKeyList"
import { PairingCodeBox } from "./PairingCodeBox"

/** Profil: Browser-Erweiterung koppeln (Einmal-Code erzeugen) und gekoppelte Browser entfernen.
 *  Anlegen und Entfernen geht nur mit Login-Sitzung (der Server lehnt API-Keys ab). */
export function BrowserPairingSection() {
  const { t } = useTranslation("profile")
  const { t: tCommon } = useTranslation("common")
  const [keys, setKeys] = useState<BrowserKey[]>([])
  const [loading, setLoading] = useState(true)
  const [code, setCode] = useState<PairingCode | null>(null)
  const [creating, setCreating] = useState(false)
  const [copied, setCopied] = useState(false)
  const [removeTarget, setRemoveTarget] = useState<BrowserKey | null>(null)
  const [removing, setRemoving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fail = useCallback((reason: unknown) => {
    setError(reason instanceof Error ? reason.message : tCommon("status.error"))
  }, [tCommon])

  const load = useCallback(async () => {
    try {
      setKeys(await browserApi.listKeys())
    } catch (reason) {
      fail(reason)
    } finally {
      setLoading(false)
    }
  }, [fail])

  useEffect(() => {
    const initial = window.setTimeout(load, 0)
    return () => window.clearTimeout(initial)
  }, [load])

  async function handleCreate() {
    if (creating) return
    setCreating(true)
    setError(null)
    try {
      setCode(await browserApi.createCode())
    } catch (reason) {
      fail(reason)
    } finally {
      setCreating(false)
    }
  }

  async function handleRemove() {
    if (!removeTarget) return
    setRemoving(true)
    setError(null)
    try {
      await browserApi.removeKey(removeTarget.key_id)
      setRemoveTarget(null)
      await load()
    } catch (reason) {
      fail(reason)
      setRemoveTarget(null)
    } finally {
      setRemoving(false)
    }
  }

  async function handleCopy() {
    if (!code) return
    try {
      await navigator.clipboard.writeText(code.code)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch (reason) {
      fail(reason)
    }
  }

  return (
    <>
      <AdminPanel title={t("browser.title")} description={t("browser.subtitle")} icon={PlugZap} bodyClassName="space-y-4">
        {error && <AdminFeedback tone="danger">{error}</AdminFeedback>}
        {loading && <AdminFeedback loading>{t("browser.loading")}</AdminFeedback>}
        {code && <PairingCodeBox code={code} copied={copied} onCopy={handleCopy} onDismiss={() => { setCode(null); setCopied(false) }} />}
        <AdminAction tone="primary" onClick={handleCreate} disabled={creating}>
          <Plus size={14} />{t("browser.create")}
        </AdminAction>
        <h3 className="text-xs font-semibold text-zinc-300">{t("browser.devices")}</h3>
        {!loading && <BrowserKeyList keys={keys} onRemove={setRemoveTarget} />}
      </AdminPanel>

      {removeTarget && (
        <AdminConfirmDialog
          title={t("browser.remove")}
          confirmLabel={t("browser.remove")}
          cancelLabel={tCommon("actions.cancel")}
          onConfirm={handleRemove}
          onClose={() => setRemoveTarget(null)}
          busy={removing}
        >
          {t("browser.remove_confirm", { name: removeTarget.device_name })}
        </AdminConfirmDialog>
      )}
    </>
  )
}
