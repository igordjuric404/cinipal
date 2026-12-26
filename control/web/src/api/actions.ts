import { ApiError, api, type Page } from "./client";
import type { Permission } from "./auth";

export type PolicyMode = "blocked" | "needs_approval" | "always_allow";

export const ACTIVITY_STATUSES = [
  "needs_approval",
  "running",
  "executed",
  "failed",
  "blocked",
  "dismissed",
  "expired",
] as const;

export type ActivityStatus = (typeof ACTIVITY_STATUSES)[number];

export const ACTIVITY_STATUS_LABELS: Record<ActivityStatus, string> = {
  needs_approval: "Needs approval",
  running: "Running",
  executed: "Executed",
  failed: "Failed",
  blocked: "Blocked",
  dismissed: "Dismissed",
  expired: "Expired",
};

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
  time: string;
  integration: string;
  action: string;
  investigation_id: string;
  requested_by: string;
  status: ActivityStatus;
  approver_id: string | null;
  outcome: string | null;
  policy_applied?: string | null;
  origin?: string | null;
  alert_id?: string | null;
  denial_reason?: "not_linked" | "bot" | "no_run_right" | "missing_action_rights" | null;
}

export interface ActivityQuery {
  status?: ActivityStatus;
  requester?: string;
  action?: string;
  integration?: string;
  start?: string;
  end?: string;
  days?: number;
}

export const listPolicies = () => api.get<Page<ActionPolicy>>("/api/v1/actions/policies");
export const setPolicy = (action: string, policy: PolicyMode) =>
  api.put<ActionPolicy>(`/api/v1/actions/policies/${action}`, { policy });

export const listActivity = (query: ActivityQuery = {}) =>
  api.get<Page<ActionActivity>>("/api/v1/actions/activity", query as Record<string, string | number | undefined>);

export const dismissApproval = (id: string) =>
  api.post<{ id: string; state: "dismissed" }>(`/api/v1/actions/approvals/${encodeURIComponent(id)}/dismiss`, {});

export function activityCsvUrl(query: ActivityQuery = {}, source: "actions" | "audit" = "actions"): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  if (source !== "actions") params.set("source", source);
  const qs = params.toString();
  return qs ? `/api/v1/activity.csv?${qs}` : "/api/v1/activity.csv";
}

export async function exportActivityCsv(
  query: ActivityQuery = {},
  source: "actions" | "audit" = "actions",
): Promise<string> {
  const url = new URL(activityCsvUrl(query, source), window.location.origin);
  let response: Response;
  try {
    response = await fetch(url, {
      method: "GET",
      headers: { Accept: "text/csv" },
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "unavailable", "Cinipal cannot be reached. Check your connection and try again.");
  }
  if (!response.ok) {
    const parsed = await response.json().catch(() => null);
    const error = parsed?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "internal",
      error?.message ?? `The request failed (${response.status}).`,
      error?.retry_after,
    );
  }
  return response.text();
}
