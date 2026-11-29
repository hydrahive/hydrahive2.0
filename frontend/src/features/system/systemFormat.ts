export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`
}

export function formatUptime(seconds: number, t: (key: string, options?: Record<string, unknown>) => string): string {
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  // Schlüssel und Platzhalter wie in locales/*/system.json („uptime.days“: {{d}}d {{h}}h, „uptime.hours“: {{h}}h {{m}}m).
  if (days > 0) return t("uptime.days", { d: days, h: hours })
  const minutes = Math.floor((seconds % 3600) / 60)
  return t("uptime.hours", { h: hours, m: minutes })
}
