import { useTranslation } from "react-i18next"
import { useAuthStore } from "@/features/auth/useAuthStore"
import { CredentialsPanel } from "@/features/credentials/CredentialsPanel"
import { AdminOverlay } from "./AdminOverlay"
import { ADMIN_OVERLAY_THEME } from "@/shared/brand/boxThemes"

/**
 * Zugangsdaten als Fenster (`?section=credentials`, alte Adresse `/credentials`). Inhalt ist dasselbe
 * CredentialsPanel wie im Settings-Hub (Welle 2, E2); Admin-Teile blendet das Panel per Rolle ein.
 */
export function CredentialsOverlay({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation("credentials")
  const isAdmin = useAuthStore((s) => s.role) === "admin"
  return (
    <AdminOverlay theme={ADMIN_OVERLAY_THEME["credentials"]}
      eyebrow={isAdmin ? "Admin" : undefined}
      title={t("title")}
      onClose={onClose}
      maxWidthClass="max-w-4xl"
    >
      <CredentialsPanel />
    </AdminOverlay>
  )
}
