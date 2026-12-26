import { api, type Page } from "./client";

export type InvestigationStatus = "queued" | "running" | "paused_spend" | "stopping" | "completed" | "failed" | "cancelled";
export type InvestigationSource = "alert" | "manual" | "worker" | "api" | "slack";

export type InvestigationDecision = "closed" | "escalated" | "would_close" | "would_escalate" | "none";

export interface Investigation {
  decision?: InvestigationDecision;
  id: string;
  title: string;
  service: string | null;
  status: InvestigationStatus;
  source: InvestigationSource;
  started_by: { id: string; email: string } | null;
  alert_id: string | null;
  created_at: string;
  closed_at: string | null;
}

export interface Theory {
  id: string;
  statement: string;
  status: "testing" | "confirmed" | "ruled_out";
  evidence_ids: string[];
}

export interface Evidence {
  id: string;
  source: string;
  summary: string;
  query: string;
  observed_at: string;
}

export interface Report {
  /** Markdown. `[1]` refers to the citation with that label. */
  markdown: string;
  citations: { id: string; label: string; title: string; investigation_id?: string }[];
}

export interface InvestigationDetail extends Investigation {
  theories: Theory[];
  evidence: Evidence[];
  report: Report | null;
  my_feedback: "up" | "down" | null;
}

export interface Citation {
  id: string;
  investigation_id: string;
  source: string;
  query: string;
  result_hash: string;
  summary: string;
  range_start: string;
  range_end: string;
}

export interface Alert {
  id: string;
  name: string;
  service: string;
  severity: "critical" | "warning" | "info";
  state: "firing" | "resolved";
  started_at: string;
  investigation_id: string | null;
}

export interface TimeWindow {
  start: string;
  end: string;
  source: "explicit" | "inferred";
}

export interface Extraction {
  service: string | null;
  environment: string | null;
  alert_name: string | null;
  error_strings: string[];
  window: TimeWindow;
}

export interface StartInvestigation {
  question?: string;
  alert_id?: string;
  depth?: "triage" | "adaptive" | "always_deep";
  extraction?: Extraction;
}

const BASE = "/api/v1/investigations";

export const listInvestigations = (query: { scope: "mine" | "all"; cursor?: string; limit?: number; decision?: InvestigationDecision }) =>
  api.get<Page<Investigation>>(BASE, query);
/** Opening an investigation also records that the caller viewed it. */
export const getInvestigation = (id: string) => api.get<InvestigationDetail>(`${BASE}/${id}`);
export const getInvestigationMilestones = (id: string) =>
  api.get<{ parent_id: string | null; reinvestigation_of: string | null }>(`${BASE}/${id}/milestones`);
export const startInvestigation = (body: StartInvestigation) => api.post<Investigation>(BASE, body);
export const extractInvestigation = (text: string) => api.post<Extraction>(`${BASE}/extract`, { text });
export const steerInvestigation = (id: string, message: string) =>
  api.post<{ queued: true }>(`${BASE}/${id}/steer`, { message });
export const askFollowUp = (id: string, question: string) =>
  api.post<{ queued: true }>(`${BASE}/${id}/messages`, { question });
export const reinvestigate = (id: string) => api.post<Investigation>(`${BASE}/${id}/reinvestigate`);
export const sendFeedback = (id: string, value: "up" | "down", comment?: string) =>
  api.post<{ value: "up" | "down" }>(`${BASE}/${id}/feedback`, { value, comment });
export const getCitation = (id: string, investigationId?: string) => api.get<Citation>(investigationId
  ? `${BASE}/${encodeURIComponent(investigationId)}/evidence/${encodeURIComponent(id)}`
  : `/api/v1/citations/${encodeURIComponent(id)}`);
export const listAlerts = () => api.get<Page<Alert>>("/api/v1/alerts");

export const reviewSpend = (id: string, approve: boolean) =>
  api.post<{ state: "approved" | "rejected" }>(`/api/v1/investigations/${id}/spend-review`, { approve });
