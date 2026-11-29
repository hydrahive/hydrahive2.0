import { useTranslation } from "react-i18next"
import { AdminOverlay } from "@/features/cockpit/admin/AdminOverlay"
import { ADMIN_OVERLAY_THEME } from "@/shared/brand/boxThemes"
import { RESEARCH_NS } from "./researchI18n"
import { ResearchApisView } from "./ResearchApisView"

/** Fenster „Recherche-Quellen“ (Review-Welle 3, W3c, R9): `?section=research-apis`, nur Admin. */
export function ResearchApisOverlay({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation(RESEARCH_NS)
  return (
    <AdminOverlay theme={ADMIN_OVERLAY_THEME["research-apis"]}
      eyebrow="Admin"
      title={t("title")}
      description={t("description")}
      onClose={onClose}
      maxWidthClass="max-w-4xl"
    >
      <ResearchApisView />
    </AdminOverlay>
  )
}
