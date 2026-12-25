import { api } from "./client";

export interface Preferences {
  /** IANA name, for example "Europe/Belgrade". */
  timezone: string;
  hour24: boolean;
}

export interface UsageRow {
  user: { id: string; email: string };
  investigations: number;
  chats: number;
  tokens: number;
}

export interface Usage {
  /** "not_metered" until M12 lands: every number is then zero. */
  source: "metered" | "not_metered";
  rows: UsageRow[];
}

export interface Retention {
  statement: string;
  session_state_retention_days: number;
  learned_knowledge_retention: "keep" | "expire_after_days";
}

export interface SlackLinkCodeResponse {
  code: string;
  expires_at: string;
  command: string;
}

export const getPreferences = () => api.get<Preferences>("/api/v1/me/preferences");
export const savePreferences = (body: Preferences) => api.put<Preferences>("/api/v1/me/preferences", body);
export const getMyUsage = () => api.get<Usage>("/api/v1/usage/me");
export const getOrgUsage = () => api.get<Usage>("/api/v1/usage");
export const getRetention = () => api.get<Retention>("/api/v1/settings/retention");
export const createSlackLinkCode = () => api.post<SlackLinkCodeResponse>("/api/v1/slack/link-code");
