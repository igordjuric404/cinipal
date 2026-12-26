import { api } from "../../api/client";
import type { Connection } from "../../api/connections";

export type CatalogVendorId =
  | "mcp"
  | "grafana"
  | "prometheus"
  | "loki"
  | "datadog"
  | "newrelic"
  | "splunk"
  | "elasticsearch"
  | "honeycomb"
  | "dynatrace"
  | "sentry"
  | "jaeger"
  | "pagerduty"
  | "opsgenie"
  | "incidentio"
  | "rootly"
  | "aws"
  | "cloudwatch"
  | "kubernetes"
  | "slack"
  | "teams"
  | "discord"
  | "mattermost"
  | "github"
  | "gitlab"
  | "jira"
  | "linear";

export interface CreateCatalogConnectionBody {
  vendor: CatalogVendorId;
  name: string;
  url: string;
  token: string;
}

export interface CustomMcpServer {
  id: string;
  name: string;
  url: string;
  transport: "streamable_http" | "sse";
  auth_mode: "bearer" | "none" | "header";
  status: "connected" | "degraded";
  tools_count: number;
  last_checked_at: string;
}

export type WebhookSource =
  | "grafana"
  | "pagerduty"
  | "datadog"
  | "opsgenie"
  | "custom"
  | "sentry"
  | "cloudwatch"
  | "incident_channel";

export type WebhookConnectionKind = "generic" | "sentry" | "grafana" | "cloudwatch" | "poller" | "channel";

export interface WebhookEndpoint {
  id: string;
  name: string;
  kind: WebhookConnectionKind;
  source: WebhookSource;
  endpoint_url: string;
  channel_endpoint_url: string;
  token_prefix: string;
  token_created_at: string | null;
  created_at: string | null;
  disabled_at: string | null;
  auto_investigate: boolean;
  min_severity: "critical" | "warning" | "info";
  deliveries_24h: number;
  enabled: boolean;
  health_status: "healthy" | "unhealthy" | null;
  last_health_at: string | null;
  last_health_errors: string[];
}

export interface WebhookEndpointWithToken extends WebhookEndpoint {
  token: string;
}

export interface NormalizedTestAlert {
  id: string;
  source_id: string;
  fingerprint: string;
  action: "fire" | "warn" | "resolve";
  time: string;
  labels: Record<string, unknown>;
  annotations: Record<string, unknown>;
}

export interface WebhookHealthCheckResult {
  ok: boolean;
  status: "healthy" | "unhealthy";
  errors: string[];
  missing_fields: string[];
  alerts: NormalizedTestAlert[];
  checked_at: string;
}

export interface SlackChannelRule {
  id: string;
  channel: string;
  type: "incident_hub" | "dedicated_incident" | "service_triage" | "ask_only";
  auto_investigate: boolean;
  post_runbook_draft: boolean;
}

export interface SlackBehaviorConfig {
  channel_prefix: string;
  auto_create_incident_channel: boolean;
  auto_invite_oncall: boolean;
  reply_mode: "thread_only" | "channel_summary";
  auto_archive_hours: number;
  channels: SlackChannelRule[];
}

export const createCatalogConnection = (body: CreateCatalogConnectionBody) =>
  api.post<Connection>("/api/v1/connections", body);

export const listCustomMcpServers = () => api.get<{ items: CustomMcpServer[] }>("/api/v1/integrations/mcp-servers");

export const createCustomMcpServer = (body: {
  name: string;
  url: string;
  transport: "streamable_http" | "sse";
  auth_mode: "bearer" | "none" | "header";
}) => api.post<CustomMcpServer>("/api/v1/integrations/mcp-servers", body);

export const testCustomMcpServer = (id: string) =>
  api.post<CustomMcpServer>(`/api/v1/integrations/mcp-servers/${id}/test`);

export const listWebhookEndpoints = () =>
  api.get<{ items: WebhookEndpoint[]; next_cursor?: string | null }>("/api/v1/alert-connections");

export const createWebhookEndpoint = (body: {
  name: string;
  source: WebhookEndpoint["source"];
  kind?: WebhookConnectionKind;
  auto_investigate: boolean;
  min_severity: WebhookEndpoint["min_severity"];
  template?: Record<string, unknown>;
}) => api.post<WebhookEndpointWithToken>("/api/v1/alert-connections", body);

export const toggleWebhookEndpoint = (id: string, enabled: boolean) =>
  api.put<WebhookEndpoint>(`/api/v1/alert-connections/${id}`, { enabled });

export const rotateWebhookToken = (id: string) =>
  api.post<WebhookEndpointWithToken>(`/api/v1/alert-connections/${id}/rotate-token`);

export const testWebhookEndpoint = (id: string, payload: unknown) =>
  api.post<WebhookHealthCheckResult>(`/api/v1/alert-connections/${id}/test`, { payload });

export const getSlackBehavior = () => api.get<SlackBehaviorConfig>("/api/v1/integrations/slack-behavior");

export const saveSlackBehavior = (body: SlackBehaviorConfig) =>
  api.put<SlackBehaviorConfig>("/api/v1/integrations/slack-behavior", body);
