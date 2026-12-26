import { api } from "./client";

export type Role = "admin" | "member";

/** Permission names of the role matrix (M04-02, control/authz.py). */
export type Permission =
  | "investigations.run"
  | "investigations.read_own"
  | "investigations.read_all"
  | "sessions.read"
  | "knowledge.read"
  | "knowledge.write"
  | "events.read"
  | "actions.approve"
  | "actions.policy"
  | "connections.manage"
  | "keys.manage_own"
  | "triggers.manage"
  | "analytics.read"
  | "limits.manage";

export interface Me {
  user: { id: string; email: string };
  org_id: string;
  /** null until M04-02 adds roles to the backend. */
  role: Role | null;
  permissions: Permission[];
  expires_at: string;
}

export interface Providers {
  oidc: { enabled: boolean; login_url: string; problem: string | null };
  local: { enabled: boolean };
}

export const getMe = () => api.get<Me>("/auth/me");
export const getProviders = () => api.get<Providers>("/auth/providers");
export const logout = () => api.post<void>("/auth/logout");
