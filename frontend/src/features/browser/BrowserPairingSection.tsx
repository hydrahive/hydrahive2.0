import { useCallback, useEffect, useReducer, useState } from "react"
import { Plus, PlugZap } from "lucide-react"
import { useTranslation } from "react-i18next"
import { AdminAction, AdminConfirmDialog, AdminFeedback, AdminPanel } from "@/features/cockpit/admin/ui"
import { browserApi } from "./api"
import { downloadExtension, saveBlob } from "./downloadExtension"
import { ExtensionDownload } from "./ExtensionDownload"
import { BrowserKeysView } from "./BrowserKeysView"
import { PairingCodeBox } from "./PairingCodeBox"
import { initialPairingState, pairingReducer } from "./pairingState"

/** So oft die Liste neu geladen und der Code auf Ablauf geprüft wird, solange ein Code offen ist. */
const POLL_MS = 4000

/** Profil: Browser-Erweiterung koppeln (Einmal-Code erzeugen) und gekoppelte Browser entfernen.
 *  Anlegen und Entfernen geht nur mit Login-Sitzung (der Server lehnt API-Keys ab). */
export function BrowserPairingSection() {
  const { t } = useTranslation("profile")
  const { t: tCommon } = useTranslation("common")
  const [state, dispatch] = useReducer(pairingReducer, initialPairingState)
  const [creating, setCreating] = useState(false)
  const [copied, setCopied] = useState(false)
  const [removing, setRemoving] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fail = useCallback((reason: unknown) => {
    setError(reason instanceof Error ? reason.message : tCommon("status.error"))
  }, [tCommon])

  const load = useCallback(async () => {
    try {
      dispatch({ type: "loaded", keys: await browserApi.listKeys() })
    } catch {
      dispatch({ type: "loadFailed" })
    }
  }, [])

  useEffect(() => {
    const initial = window.setTimeout(load, 0)
    return () => window.clearTimeout(initial)
  }, [load])

  // Solange ein Code offen ist: Liste neu laden (neuer Browser = gekoppelt, Code verschwindet) und Ablauf prüfen.
  const codeOpen = state.code !== null
  useEffect(() => {
    if (!codeOpen) return
    const timer = window.setInterval(() => {
      dispatch({ type: "tick", now: Date.now() })
      void load()
    }, POLL_MS)
    return () => window.clearInterval(timer)
  }, [codeOpen, load])

  async function handleCreate() {
    if (creating) return
    setCreating(true)
    setError(null)
    try {
      dispatch({ type: "codeCreated", code: await browserApi.createCode() })
    } catch (reason) {
      fail(reason)
    } finally {
      setCreating(false)
    }
  }

  async function handleRemove() {
    if (!state.removeTarget) return
    setRemoving(true)
    setError(null)
    try {
      await browserApi.removeKey(state.removeTarget.key_id)
      dispatch({ type: "cancelRemove" })
      await load()
    } catch (reason) {
      fail(reason)
      dispatch({ type: "cancelRemove" })
    } finally {
      setRemoving(false)
    }
  }

  async function handleDownload() {
    if (downloading) return
    setDownloading(true)
    setError(null)
    try {
      const { filename, blob } = await downloadExtension()
      saveBlob(filename, blob)
    } catch (reason) {
      fail(reason)
    } finally {
      setDownloading(false)
    }
  }

  async function handleCopy() {
    if (!state.code) return
    try {
      await navigator.clipboard.writeText(state.code.code)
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
        <ExtensionDownload busy={downloading} onDownload={handleDownload} />
        {state.code && (
          <PairingCodeBox
            code={state.code}
            copied={copied}
            onCopy={handleCopy}
            onDismiss={() => { dispatch({ type: "codeDismissed" }); setCopied(false); void load() }}
          />
        )}
        <AdminAction tone="primary" onClick={handleCreate} disabled={creating}>
          <Plus size={14} />{t("browser.create")}
        </AdminAction>
        <h3 className="text-xs font-semibold text-zinc-300">{t("browser.devices")}</h3>
        <BrowserKeysView
          load={state.load}
          keys={state.keys}
          onRemove={(key) => dispatch({ type: "askRemove", key })}
          onRetry={() => { dispatch({ type: "reload" }); void load() }}
        />
      </AdminPanel>

      {state.removeTarget && (
        <AdminConfirmDialog
          title={t("browser.remove")}
          confirmLabel={t("browser.remove")}
          cancelLabel={tCommon("actions.cancel")}
          onConfirm={handleRemove}
          onClose={() => dispatch({ type: "cancelRemove" })}
          busy={removing}
        >
          {t("browser.remove_confirm", { name: state.removeTarget.device_name })}
        </AdminConfirmDialog>
      )}
    </>
  )
}
