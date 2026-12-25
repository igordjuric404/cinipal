import { api } from "../../api/client";

export type OnCallDecision = "escalated" | "auto_handled" | "suppressed";
export type OnCallStatus = "open" | "acknowledged" | "resolved";
export type OnCallSeverity = "critical" | "warning" | "info";

export interface PagerNote {
  id: string;
  author: string;
  text: string;
  createdAt: string;
}

export interface OnCallIncident {
  id: string;
  title: string;
  service: string;
  severity: OnCallSeverity;
  decision: OnCallDecision;
  status: OnCallStatus;
  source: "Grafana" | "PagerDuty" | "Prometheus" | "Datadog";
  triggeredAt: string;
  updatedAt: string;
  responder: string;
  decisionReason: string;
  investigationId?: string;
  pagerNotes: PagerNote[];
}

export interface OnCallRotation {
  primary: string;
  secondary: string;
  shiftEndsAt: string;
  provider: string;
}

export interface OnCallDashboardResponse {
  items: OnCallIncident[];
  next_cursor: string | null;
  rotation: OnCallRotation;
  counts: {
    all: number;
    escalated: number;
    auto_handled: number;
    suppressed: number;
    open: number;
  };
}

export interface EscalationVersion {
  version: number;
  createdAt: string;
  author: string;
  summary: string;
  content: string;
}

export interface EscalationCriteriaResponse {
  currentVersion: number;
  content: string;
  versions: EscalationVersion[];
}

export interface DigestSections {
  escalatedSummary: boolean;
  autoHandledWins: boolean;
  suppressedNoise: boolean;
  mttrMetrics: boolean;
  openFollowUps: boolean;
}

export interface DigestSettings {
  enabled: boolean;
  cadence: "daily" | "shift_handoff" | "weekly";
  sendTimeUtc: string;
  timezone: string;
  slackChannel: string;
  sections: DigestSections;
  lastSentAt: string;
  updatedAt: string;
}

export const getOnCallDashboard = () => api.get<OnCallDashboardResponse>("/api/v1/oncall/dashboard");

export const actOnIncident = (id: string, action: "acknowledge" | "resolve" | "reopen") =>
  api.post<OnCallIncident>(`/api/v1/oncall/incidents/${id}/action`, { action });

export const addPagerNote = (id: string, text: string) =>
  api.post<OnCallIncident>(`/api/v1/oncall/incidents/${id}/notes`, { text });

export const getEscalationCriteria = () =>
  api.get<EscalationCriteriaResponse>("/api/v1/oncall/escalation-criteria");

export const saveEscalationCriteria = (content: string, summary: string) =>
  api.put<EscalationCriteriaResponse>("/api/v1/oncall/escalation-criteria", { content, summary });

export const restoreEscalationCriteria = (version: number) =>
  api.post<EscalationCriteriaResponse>("/api/v1/oncall/escalation-criteria/restore", { version });

export const getDigestSettings = () => api.get<DigestSettings>("/api/v1/oncall/digest");

export const updateDigestSettings = (settings: Omit<DigestSettings, "lastSentAt" | "updatedAt">) =>
  api.put<DigestSettings>("/api/v1/oncall/digest", settings);

export const sendTestDigest = () => api.post<{ sentAt: string; channel: string }>("/api/v1/oncall/digest/test");
