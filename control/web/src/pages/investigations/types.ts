import type { Alert, Citation, Investigation, InvestigationDetail, StartInvestigation } from "../../api/investigations";

export type DepthMode = "default" | "lightning";
export type SeverityLevel = "critical" | "warning" | "info";

export interface AlertLabels {
  source: string;
  namespace: string;
  cluster: string;
  rule_id: string;
}

export interface TrackedIssue {
  id: string;
  key: string;
  url: string;
  title: string;
  created_at: string;
}

export interface EnrichedInvestigation extends Investigation {
  severity?: SeverityLevel;
  depth_mode?: DepthMode;
  confidence?: number;
  alert_labels?: AlertLabels;
  skills?: string[];
  reference_time?: string | null;
  timezone?: string | null;
  tracked_issue?: TrackedIssue | null;
  parent_investigation_id?: string | null;
  parent_id?: string | null;
  reinvestigation_of?: string | null;
}

export interface EnrichedAlert extends Alert {
  labels?: AlertLabels;
  triage_status?: "triaged" | "escalated" | "suppressed" | "pending";
}

export interface SubAgentActivity {
  id: string;
  name: string;
  role: string;
  status: "running" | "completed" | "queued";
  current_step: string;
  findings_count: number;
  started_at: string;
  elapsed_seconds: number;
}

export interface TimelineEntry {
  id: string;
  timestamp: string;
  kind: "event" | "evidence" | "action" | "agent" | "steer";
  title: string;
  detail: string;
  source?: string;
  status?: string;
  ref_id?: string;
}

export interface ActionProposal {
  id: string;
  action: string;
  title: string;
  connection: string;
  exact_change: string;
  reason: string;
  evidence_ids: string[];
  risk: "low" | "medium" | "high";
  reversibility: string;
  status: "pending" | "approved" | "rejected" | "always_allowed";
  decided_by?: string | null;
  decided_at?: string | null;
}

export interface TriageResult {
  verdict: "escalated" | "auto_resolved" | "needs_investigation" | "noise";
  summary: string;
  continued: boolean;
  duration_seconds: number;
}

export interface EscalationDecision {
  decision: "escalate" | "monitor" | "suppress";
  reason: string;
  cited_evidence_ids: string[];
  decided_at: string;
  latency_seconds: number;
  target_team: string;
  feedback: "helpful" | "noisy" | null;
}

export interface FollowUpItem {
  transcript_expired_at?: string | null;
  id: string;
  question: string;
  answer: string;
  state?: "queued" | "answered" | "failed" | null;
  asked_by: string;
  mentions?: string[];
  selection_quote?: string | null;
  created_at: string;
}

export interface SteerItem {
  id: string;
  message: string;
  status: "queued" | "applied";
  created_at: string;
  applied_at?: string | null;
}

export interface CitationSeriesPoint {
  timestamp: string;
  value: number;
}

export interface CitationLogLine {
  timestamp: string;
  level: "ERROR" | "WARN" | "INFO";
  pod: string;
  message: string;
}

export interface CitationPreview {
  id: string;
  source: string;
  summary: string;
  query: string;
  range_start: string;
  range_end: string;
  external_url?: string;
  series?: CitationSeriesPoint[];
  unit?: string;
  threshold?: number;
  log_lines?: CitationLogLine[];
}

export interface EnrichedCitation extends Citation {
  service?: string;
  external_url?: string;
  series?: CitationSeriesPoint[];
  unit?: string;
  threshold?: number;
  log_lines?: CitationLogLine[];
}

export interface EnrichedInvestigationDetail extends InvestigationDetail, EnrichedInvestigation {
  triage?: TriageResult;
  escalation?: EscalationDecision;
  agents?: SubAgentActivity[];
  timeline?: TimelineEntry[];
  action_proposals?: ActionProposal[];
  followups?: FollowUpItem[];
  followups_available?: boolean;
  steers?: SteerItem[];
  my_feedback_note?: string | null;
  citation_previews?: Record<string, CitationPreview>;
}

export interface ParityStartInvestigation extends StartInvestigation {
  depth_mode?: DepthMode;
  skills?: string[];
  reference_time?: string | null;
  timezone?: string | null;
}

export interface PostmortemDraft {
  title: string;
  severity: SeverityLevel;
  markdown: string;
  generated_at: string;
}
