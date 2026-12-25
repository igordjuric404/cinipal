import { api, type Page } from "./client";
import type { Permission } from "./auth";

export type PolicyMode = "blocked" | "needs_approval" | "always_allow";
export type ProposalStatus = "pending" | "approved" | "denied" | "expired" | "failed" | "unknown";

export interface ActionPolicy {
  action: string;
  title: string;
  connection: string;
  access: "read" | "write";
  policy: PolicyMode;
  required_permissions: Permission[];
}

export interface ActionActivity {
  id: string;
  action: string;
  connection: string;
  status: ProposalStatus;
  investigation_id: string;
  proposed_at: string;
  decided_at: string | null;
  approved_by: { id: string; email: string } | null;
  denial_reason: "not_linked" | "bot" | "no_run_right" | "missing_action_rights" | null;
}

export const listPolicies = () => api.get<Page<ActionPolicy>>("/api/v1/actions/policies");
export const setPolicy = (action: string, policy: PolicyMode) =>
  api.put<ActionPolicy>(`/api/v1/actions/policies/${action}`, { policy });
export const listActivity = (query: { action?: string; connection?: string; status?: ProposalStatus } = {}) =>
  api.get<Page<ActionActivity>>("/api/v1/actions/activity", query);
