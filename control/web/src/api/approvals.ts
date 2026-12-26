import { api } from "./client";

export interface ApprovalRequest {
  id: string;
  tool_id: string;
  action: string;
  params: Record<string, unknown>;
  target: string;
  reason: string;
}

export type ApprovalAction = "approve" | "reject";

export const listApprovals = () => api.get<{ items: ApprovalRequest[] }>("/api/v1/approvals");

export const decideApproval = (id: string, action: ApprovalAction) =>
  api.post<{ state: "approved" | "rejected" }>(`/api/v1/approvals/${encodeURIComponent(id)}/${action}`);
