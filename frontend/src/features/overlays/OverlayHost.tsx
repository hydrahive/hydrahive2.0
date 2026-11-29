import { Lock, X } from "lucide-react"
import { lazy, Suspense, useMemo } from "react"
import { useTranslation } from "react-i18next"
import { useMyAccess } from "@/features/access/useMyAccess"
import { useAuthStore } from "@/features/auth/useAuthStore"
import type { MyAccess } from "@/features/access/types"
import { OVERLAYS, overlayAllowed, type OverlayComponent, type OverlayId } from "./registry"
import { useOverlay } from "./useOverlay"

// Je Fenster genau eine lazy-Komponente (stabil über Renders, Chunk erst beim Öffnen).
const lazyCache = new Map<OverlayId, OverlayComponent>()
function lazyOverlay(id: OverlayId): OverlayComponent {
  let c = lazyCache.get(id)
  if (!c) {
    c = lazy(OVERLAYS[id].load)
    lazyCache.set(id, c)
  }
  return c
}

/**
 * Freigaben für den Host: geladene Freigaben, sonst die Rolle aus der Anmeldung.
 * So sehen Admins ihr Fenster sofort, auch bevor /api/access/me geantwortet hat.
 */
function effectiveAccess(access: MyAccess | null, role: string | null): MyAccess | null {
  if (access) return access
  if (role === "admin") return { admin: true, capabilities: {}, declared: [], groups: [] }
  return null
}

/**
 * Rendert das per `?section=<id>` gewählte Fenster über jeder Seite (Review-Welle 2, W2a).
 * Unbekannte `section` → nichts. Ohne Freigabe → Hinweis „Kein Zugriff“, das Fenster wird nicht geladen.
 * Solange die Freigaben eines Nutzers noch laden, wird nichts gezeigt (kein Aufblitzen des Hinweises).
 */
export function OverlayHost() {
  const { overlay, close } = useOverlay()
  const access = useMyAccess()
  const role = useAuthStore((s) => s.role)
  const effective = useMemo(() => effectiveAccess(access, role), [access, role])

  if (!overlay || !effective) return null
  if (!overlayAllowed(OVERLAYS[overlay], effective)) return <OverlayNoAccess onClose={close} />
  const Overlay = lazyOverlay(overlay)
  return (
    <Suspense fallback={null}>
      <Overlay key={overlay} onClose={close} />
    </Suspense>
  )
}

/** Hinweis statt Fenster, wenn die Freigabe fehlt (Texte aus access.json: no_access). */
export function OverlayNoAccess({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation("access")
  const { t: tc } = useTranslation("common")
  return (
    <div className="fixed inset-0 z-[80] grid place-items-center bg-black/60 p-4" role="dialog" aria-modal="true"
      aria-labelledby="overlay-no-access-title" data-overlay-no-access="1">
      <div className="relative w-full max-w-sm rounded-[6px] border border-s-rand bg-s-box p-6 text-center shadow-xl">
        <button type="button" onClick={onClose} aria-label={tc("actions.close")} title={tc("actions.close")}
          className="absolute right-2 top-2 rounded p-1 text-[#9aa7bc] hover:bg-white/5 hover:text-[#e8eef8]">
          <X size={16} />
        </button>
        <Lock size={28} className="mx-auto mb-3 text-[#9aa7bc]" />
        <h2 id="overlay-no-access-title" className="text-lg font-bold text-[#e8eef8]">{t("no_access.title")}</h2>
        <p className="mt-2 text-sm text-[#9aa7bc]">{t("no_access.text")}</p>
      </div>
    </div>
  )
}
