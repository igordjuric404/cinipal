import { api, type Page } from "./client";

export type ConnectionHealth = "healthy" | "failed" | "stale" | "revoked";

/** Saved credentials are never part of any answer. */
export interface Connection {
  id: string;
  vendor: string;
  name: string;
  url: string;
  access: "read_only";
  health: ConnectionHealth;
  last_checked_at: string | null;
  last_error: string | null;
}

export interface NewConnection {
  vendor: "grafana";
  name: string;
  url: string;
  token: string;
}

const BASE = "/api/v1/connections";

export const listConnections = () => api.get<Page<Connection>>(BASE);
export const createConnection = (body: NewConnection) => api.post<Connection>(BASE, body);
export const testConnection = (id: string) => api.post<Connection>(`${BASE}/${id}/test`);
export const rotateConnection = (id: string, token: string) => api.post<Connection>(`${BASE}/${id}/rotate`, { token });
export const revokeConnection = async (id: string) => {
  if (__MOCK_API__) return api.post<Connection>(`${BASE}/${id}/revoke`);
  await api.post(`${BASE}/${id}/credentials/revoke`);
  return api.get<Connection>(`${BASE}/${id}`);
};

export const listConnectionCapabilities = () => api.get<{ items: { id: string }[] }>(`${BASE}/capabilities`);
export const createPluginConnection = (body: {
  plugin: string; name: string; config: Record<string, string>; credentials?: Record<string, string>;
}) => api.post<Connection>(BASE, body);
