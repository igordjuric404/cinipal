import { api } from "../../api/client";
import type { Connection } from "../../api/connections";

export type CatalogVendorId =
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

export interface WebhookEndpoint {
  id: string;
  name: string;
  source: "grafana" | "pagerduty" | "datadog" | "opsgenie" | "custom";
  endpoint_url: string;
  signing_secret_hint: string;
  auto_investigate: boolean;
  min_severity: "critical" | "warning" | "info";
  deliveries_24h: number;
  enabled: boolean;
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

export const listWebhookEndpoints = () => api.get<{ items: WebhookEndpoint[] }>("/api/v1/integrations/webhooks");

export const createWebhookEndpoint = (body: {
  name: string;
  source: WebhookEndpoint["source"];
  auto_investigate: boolean;
  min_severity: WebhookEndpoint["min_severity"];
}) => api.post<WebhookEndpoint>("/api/v1/integrations/webhooks", body);

export const toggleWebhookEndpoint = (id: string, enabled: boolean) =>
  api.put<WebhookEndpoint>(`/api/v1/integrations/webhooks/${id}`, { enabled });

export const getSlackBehavior = () => api.get<SlackBehaviorConfig>("/api/v1/integrations/slack-behavior");

export const saveSlackBehavior = (body: SlackBehaviorConfig) =>
  api.put<SlackBehaviorConfig>("/api/v1/integrations/slack-behavior", body);
