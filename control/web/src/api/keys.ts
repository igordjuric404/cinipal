import { api, type Page } from "./client";

export type KeyKind = "personal" | "mcp";

export interface ApiKey {
  id: string;
  kind: KeyKind;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
}

export const listKeys = () => api.get<Page<ApiKey>>("/api/v1/keys");
/** `plain_key` appears only in this answer. Show it once and do not store it. */
export const createKey = (kind: KeyKind) => api.post<ApiKey & { plain_key: string }>("/api/v1/keys", { kind });
export const revokeKey = (id: string) => api.post<ApiKey>(`/api/v1/keys/${id}/revoke`);
