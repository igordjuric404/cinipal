import { api } from "../../api/client";

export type AnalyticsRangePreset = "7d" | "30d" | "90d" | "custom";

export interface AnalyticsKpi {
  id: "mttr" | "investigations" | "auto_resolved" | "feedback_accuracy";
  label: string;
  value: string;
  raw_value: number;
  delta: string;
  delta_positive: boolean;
  comparison_label: string;
}

export interface AnalyticsTrendPoint {
  date: string;
  label: string;
  investigations: number;
  auto_resolved: number;
  mttr_minutes: number;
}

export interface AnalyticsHeatmapCell {
  day: number; // 0=Mon .. 6=Sun
  hour: number; // 0..23
  count: number;
}

export interface AnalyticsOriginRow {
  origin: "Alert" | "Slack" | "Web" | "API";
  count: number;
  share_pct: number;
  avg_mttr_minutes: number;
  auto_resolved_pct: number;
}

export interface AnalyticsServiceAdoption {
  service: string;
  investigations: number;
  auto_resolved_pct: number;
  mttr_minutes: number;
  trend_delta: string;
}

export interface AnalyticsTeamAdoption {
  team: string;
  active_users: number;
  total_users: number;
  investigations: number;
  slack_adoption_pct: number;
}

export interface AnalyticsDrilldownItem {
  id: string;
  title: string;
  service: string;
  team: string;
  origin: "Alert" | "Slack" | "Web" | "API";
  date: string;
  day: number;
  mttr_minutes: number;
  auto_resolved: boolean;
  feedback: "up" | "down" | null;
  status: "completed" | "running" | "failed";
}

export interface AnalyticsFeedbackNote {
  id: string;
  sentiment: "up" | "down";
  service: string;
  note: string;
  author: string;
  created_at: string;
}

export interface AnalyticsFeedbackSummary {
  thumbs_up: number;
  thumbs_down: number;
  unrated: number;
  accuracy_pct: number;
  delta_pct: string;
  top_notes: AnalyticsFeedbackNote[];
}

export interface AnalyticsUsageCategory {
  category: string;
  credits: number;
  tokens_k: number;
  share_pct: number;
}

export interface AnalyticsBurndownPoint {
  day: number;
  label: string;
  remaining_credits: number;
  ideal_credits: number;
  projected_credits: number | null;
}

export interface AnalyticsUsageSummary {
  monthly_allowance_credits: number;
  used_credits: number;
  projected_end_credits: number;
  days_remaining: number;
  categories: AnalyticsUsageCategory[];
  burndown: AnalyticsBurndownPoint[];
}

export interface AnalyticsOverview {
  range: AnalyticsRangePreset;
  from: string;
  to: string;
  kpis: AnalyticsKpi[];
  trend: AnalyticsTrendPoint[];
  heatmap: AnalyticsHeatmapCell[];
  origins: AnalyticsOriginRow[];
  services: AnalyticsServiceAdoption[];
  teams: AnalyticsTeamAdoption[];
  drilldown_items: AnalyticsDrilldownItem[];
  feedback: AnalyticsFeedbackSummary;
  usage: AnalyticsUsageSummary;
}

export type AnalyticsOriginKey = "slack" | "web" | "api" | "mcp";

export interface AnalyticsPeriodPair<T> {
  current: T;
  previous: T;
}

export interface AnalyticsRankedRow {
  id: string;
  name: string;
  sessions: number;
}

export interface AnalyticsSummaryWindow {
  start: string;
  end: string;
  previous_start: string;
  previous_end: string;
}

export interface AnalyticsSummary {
  org_id: string;
  window: AnalyticsSummaryWindow;
  metrics: {
    sessions: AnalyticsPeriodPair<number>;
    active_users: AnalyticsPeriodPair<number>;
    sessions_per_user: AnalyticsPeriodPair<number>;
    new_users: AnalyticsPeriodPair<number>;
    by_origin: AnalyticsPeriodPair<Record<AnalyticsOriginKey, number>>;
    top_users: AnalyticsPeriodPair<AnalyticsRankedRow[]>;
    top_channels: AnalyticsPeriodPair<AnalyticsRankedRow[]>;
    top_investigators: AnalyticsPeriodPair<AnalyticsRankedRow[]>;
  };
}

export interface AnalyticsSessionItem {
  id: string;
  investigation_name: string;
  user: string | null;
  starter_id: string | null;
  started_at: string;
  origin: AnalyticsOriginKey;
  slack_channel_id: string | null;
}

export interface AnalyticsSessionsResponse {
  metric: string;
  period: "current" | "previous";
  sort: "-started_at" | "started_at";
  window: { start: string; end: string };
  total: number;
  items: AnalyticsSessionItem[];
  next_cursor?: string | null;
}

export function getAnalyticsSummary(params: {
  window: string;
  top_limit?: number;
}): Promise<AnalyticsSummary> {
  return api.get<AnalyticsSummary>("/api/v1/analytics/summary", {
    window: params.window,
    top_limit: params.top_limit,
  });
}

export function getAnalyticsSessions(params: {
  metric: string;
  window: string;
  sort?: "-started_at" | "started_at";
  value?: string;
  period?: "current" | "previous";
  cursor?: string;
}): Promise<AnalyticsSessionsResponse> {
  return api.get<AnalyticsSessionsResponse>("/api/v1/analytics/sessions", {
    metric: params.metric,
    window: params.window,
    sort: params.sort,
    value: params.value,
    period: params.period,
    cursor: params.cursor,
  });
}

export function getAnalyticsOverview(params: {
  range: AnalyticsRangePreset;
  from?: string;
  to?: string;
}): Promise<AnalyticsOverview> {
  return api.get<AnalyticsOverview>("/api/v1/analytics/overview", {
    range: params.range,
    from: params.from,
    to: params.to,
  });
}
