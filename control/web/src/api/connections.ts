import { api, type Page } from "./client";

export type ConnectionHealth = "healthy" | "failed" | "stale" | "revoked";

/** Saved credentials are never part of any answer. */
export interface Connection {
  id: string;
  vendor: "grafana" | "github" | "slack" | "datadog" | "sentry";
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
export const revokeConnection = (id: string) => api.post<Connection>(`${BASE}/${id}/revoke`);
