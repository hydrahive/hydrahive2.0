import { buildErrorMessage } from "@/shared/api-client"
import { useAuthStore } from "@/features/auth/useAuthStore"

const FALLBACK_NAME = "hydrahive-browser-extension.zip"

/** Dateiname aus dem Content-Disposition-Header (nur einfache Namen; alles andere → Ersatzname). */
export function filenameFrom(contentDisposition: string | null): string {
  const match = (contentDisposition ?? "").match(/filename="([A-Za-z0-9._-]+\.zip)"/)
  return match ? match[1] : FALLBACK_NAME
}

/** Lädt die Erweiterung als ZIP. Fehler werden als Meldung geworfen (nie still), mit dem übersetzten Servertext. */
export async function downloadExtension(
  fetchImpl: typeof fetch = fetch,
  token: string = useAuthStore.getState().token ?? "",
): Promise<{ filename: string; blob: Blob }> {
  const res = await fetchImpl("/api/browser/extension.zip", { headers: { Authorization: `Bearer ${token}` } })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(buildErrorMessage(body, res.status))
  }
  return { filename: filenameFrom(res.headers.get("content-disposition")), blob: await res.blob() }
}

/** Startet das Speichern im Browser. */
export function saveBlob(filename: string, blob: Blob): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

/** Download-Ablauf mit sichtbarem Fehler: lädt, speichert und meldet jeden Fehler an `onError` (nie still). */
export async function runDownload(
  download: () => Promise<{ filename: string; blob: Blob }>,
  save: (filename: string, blob: Blob) => void,
  onError: (reason: unknown) => void,
): Promise<boolean> {
  try {
    const { filename, blob } = await download()
    save(filename, blob)
    return true
  } catch (reason) {
    onError(reason)
    return false
  }
}
