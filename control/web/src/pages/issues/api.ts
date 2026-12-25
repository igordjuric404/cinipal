import { api, type Page } from "../../api/client";

export type IssueSeverity = "critical" | "high" | "medium" | "low";
export type IssueStatus = "open" | "investigating" | "fixing" | "monitoring" | "resolved";
export type TimelineEventKind = "alert" | "investigation" | "pr" | "deploy" | "comment";

export const ISSUE_STATUS_ORDER: IssueStatus[] = [
  "open",
  "investigating",
  "fixing",
  "monitoring",
  "resolved",
];

export interface IssueLinkedInvestigation {
  id: string;
  title: string;
  status: string;
}

export interface IssueTimelineEvent {
  id: string;
  kind: TimelineEventKind;
  title: string;
  body: string;
  actor: string;
  timestamp: string;
  meta?: {
    severity?: IssueSeverity;
    investigation_id?: string;
    pr_number?: number;
    pr_repo?: string;
    pr_state?: "open" | "merged" | "closed";
    pr_url?: string;
    diff_stats?: string;
    deploy_env?: string;
    deploy_sha?: string;
    deploy_state?: "succeeded" | "rolling_back" | "rolled_back";
    alert_state?: "firing" | "resolved";
  };
}

export interface IssueChatMessage {
  id: string;
  role: "user" | "assistant";
  author: string;
  content: string;
  created_at: string;
  references?: string[];
}

export interface IssueFollowUp {
  id: string;
  title: string;
  cadence: string;
  destination: string;
  enabled: boolean;
  next_run_at: string;
  last_result: string | null;
  created_by: string;
}

export interface IssueSummary {
  id: string;
  key: string;
  title: string;
  summary: string;
  severity: IssueSeverity;
  status: IssueStatus;
  service: string;
  owner: string;
  investigation_count: number;
  alert_count: number;
  created_at: string;
  updated_at: string;
}

export interface IssueDetail extends IssueSummary {
  linked_investigations: IssueLinkedInvestigation[];
  linked_alerts: { id: string; name: string; severity: IssueSeverity; state: "firing" | "resolved" }[];
  stage_timestamps: Partial<Record<IssueStatus, string>>;
  timeline: IssueTimelineEvent[];
  chat: IssueChatMessage[];
  follow_ups: IssueFollowUp[];
}

export interface ListIssuesFilter {
  severity?: IssueSeverity;
  status?: IssueStatus;
  service?: string;
  q?: string;
}

const BASE = "/api/v1/issues";

export const listIssues = (filter: ListIssuesFilter = {}) =>
  api.get<Page<IssueSummary>>(BASE, {
    severity: filter.severity,
    status: filter.status,
    service: filter.service,
    q: filter.q,
  });

export const getIssue = (id: string) => api.get<IssueDetail>(`${BASE}/${id}`);

export const updateIssueStatus = (id: string, status: IssueStatus) =>
  api.put<IssueDetail>(`${BASE}/${id}/status`, { status });

export const addIssueComment = (id: string, body: string) =>
  api.post<IssueTimelineEvent>(`${BASE}/${id}/comments`, { body });

export const sendIssueChatMessage = (id: string, content: string) =>
  api.post<{ user_message: IssueChatMessage; assistant_message: IssueChatMessage }>(`${BASE}/${id}/chat`, { content });

export const createIssueFollowUp = (
  id: string,
  input: { title: string; cadence: string; destination: string },
) => api.post<IssueFollowUp>(`${BASE}/${id}/follow-ups`, input);

export const toggleIssueFollowUp = (id: string, followUpId: string, enabled: boolean) =>
  api.put<IssueFollowUp>(`${BASE}/${id}/follow-ups/${followUpId}`, { enabled });

export const deleteIssueFollowUp = (id: string, followUpId: string) =>
  api.post<{ deleted: boolean }>(`${BASE}/${id}/follow-ups/${followUpId}/delete`, {});
