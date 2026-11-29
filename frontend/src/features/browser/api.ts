import { api } from "@/shared/api-client"

export interface BrowserKey {
  key_id: string
  device_name: string
  created_at: string
  last_seen_at: string | null
}

export interface PairingCode {
  code: string
  expires_at: string
}

export const browserApi = {
  createCode: (ttlSeconds?: number) =>
    api.post<PairingCode>("/browser/pairing-codes", ttlSeconds ? { ttl_seconds: ttlSeconds } : {}),
  listKeys: () => api.get<BrowserKey[]>("/browser/keys"),
  removeKey: (keyId: string) => api.delete<void>(`/browser/keys/${encodeURIComponent(keyId)}`),
}
