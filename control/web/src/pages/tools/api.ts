import { api, type Page } from "../../api/client";

export type ToolPermissionValue = "blocked" | "needs_approval" | "always_allow";

export interface ToolPermissionRow {
  id: string;
  name: string;
  kind: "read" | "write";
  permission: ToolPermissionValue;
  default_permission: ToolPermissionValue;
  task_overrides: { task_id: string; permission: ToolPermissionValue }[];
  set_by: string | null;
  set_at: string | null;
  reason: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  options: { value: ToolPermissionValue; disabled_reason: string | null }[];
}

export const listTools = () => api.get<Page<ToolPermissionRow>>("/api/v1/tools");

export const setToolPermission = (
  id: string,
  body: { permission: ToolPermissionValue; confirm_name?: string; reason?: string },
) => api.put<ToolPermissionRow>(`/api/v1/tools/${encodeURIComponent(id)}/permission`, body);

export const reviewTool = (id: string) =>
  api.post<ToolPermissionRow>(`/api/v1/tools/${encodeURIComponent(id)}/review`);
