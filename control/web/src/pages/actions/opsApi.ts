import { api } from "../../api/client";

export type MatrixPermission = "allow" | "require_approval" | "deny";

export interface DisabledPermissionChoice {
  choice: MatrixPermission;
  reason: string;
}

export interface IntegrationToolPermission {
  id: string;
  integration: string;
  tool: string;
  title: string;
  access: "read" | "write";
  permission: MatrixPermission;
  disabled_choices: DisabledPermissionChoice[];
  catalog_action?: string;
}

export interface RunAsIdentity {
  id: string;
  label: string;
  description: string;
  scope_summary: string;
}

export interface ActionsMatrixConfig {
  runs_as_identity_id: string;
  identities: RunAsIdentity[];
  tools: IntegrationToolPermission[];
}

export interface ActivityAuditStep {
  timestamp: string;
  stage: string;
  actor: string;
  detail: string;
}

export interface ActivityAuditDetail {
  id: string;
  runs_as: string;
  redacted_arguments: Record<string, string | number | boolean>;
  redacted_fields: string[];
  policy_snapshot: string;
  audit_trail: ActivityAuditStep[];
}

export const getActionsMatrix = () => api.get<ActionsMatrixConfig>("/api/v1/actions/matrix");

export const updateMatrixToolPermission = (toolId: string, permission: MatrixPermission) =>
  api.put<IntegrationToolPermission>(`/api/v1/actions/matrix/tools/${toolId}`, { permission });

export const updateRunsAsIdentity = (identityId: string) =>
  api.put<{ runs_as_identity_id: string }>("/api/v1/actions/matrix/identity", {
    runs_as_identity_id: identityId,
  });

export const getActivityAudit = (activityId: string) =>
  api.get<ActivityAuditDetail>(`/api/v1/actions/activity/${activityId}/audit`);
