import { api } from "./client";

export interface Preferences {
  /** IANA name, for example "Europe/Belgrade". */
  timezone: string;
  hour24: boolean;
}

export type BillableAction = "chat" | "task" | "investigation" | "incident" | "triage";

export interface UsageTotals {
  units: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  total_tokens: number;
  num_turns: number;
  cost_usd: number | null;
  cost_basis: "reported" | "subscription";
  cost_available: boolean;
  cost_display: string;
}

export interface UsageActionRow extends UsageTotals {
  billable_action: BillableAction;
}

export interface UsageAllowance {
  limit: number | null;
  label: string;
  used: number;
  remaining: number | null;
  used_pct: number | null;
  window: "month";
  resets_at: string | null;
}

export interface LimitStateItem {
  org_id?: string;
  scope_type: "org" | "member" | "worker";
  scope_id: string;
  trigger_class: "human" | "auto" | "worker";
  window: "day" | "month";
  value: number | null;
  label: string;
  used: number;
  window_start: string;
  resets_at: string;
  headroom: boolean;
  state:
    | "ok"
    | "unlimited"
    | "exhausted"
    | "blocked_zero"
    | "blocked_until_raised_or_reset"
    | "warning"
    | "at_limit";
  warning: string | null;
}

export interface LimitsResponse {
  org_id: string;
  timezone: string;
  items: LimitStateItem[];
  warnings: string[];
}

export interface UsageRow {
  user: { id: string; email: string };
  investigations: number;
  chats: number;
  tokens: number;
  cost_usd?: number | null;
}

export interface Usage {
  org_id?: string;
  source: "metered" | "not_metered";
  timezone?: string;
  window?: { start: string; end: string } | null;
  totals?: UsageTotals;
  by_action?: UsageActionRow[];
  allowance?: UsageAllowance;
  limits?: LimitStateItem[];
  warnings?: string[];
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
export const getPersonalInstructions = () => api.get<{ body: string }>("/api/v1/me/instructions");
export const savePersonalInstructions = (body: string) =>
  api.put<{ body: string }>("/api/v1/me/instructions", { body });
export const getMyUsage = (window?: string) => api.get<Usage>("/api/v1/usage/me", { window });
export const getOrgUsage = (window?: string) => api.get<Usage>("/api/v1/usage", { window });
export const getAdminLimits = () => api.get<LimitsResponse>("/admin/limits");
export const getRetention = () => api.get<Retention>("/api/v1/settings/retention");
export const createSlackLinkCode = () => api.post<SlackLinkCodeResponse>("/api/v1/slack/link-code");

interface SlackIdentity {
  slack_user_id: string;
  slack_team_id: string;
  linked_at: string;
  confirmed_at: string | null;
}

export const getSlackIdentity = () => api.get<{ items: SlackIdentity[] }>("/api/v1/slack/identity");
export const unlinkSlackIdentity = () => api.delete<{ removed: number }>("/api/v1/slack/identity");
