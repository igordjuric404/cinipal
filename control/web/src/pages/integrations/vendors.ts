import type { ConnectionHealth } from "../../api/connections";
import type { CatalogVendorId } from "./opsApi";

export type VendorId = CatalogVendorId;

export interface VendorAdapter {
  id: VendorId;
  label: string;
  category: string;
  description: string;
  setupSupported: boolean;
  defaultName: string;
  urlPlaceholder: string;
  urlHint: string;
  tokenLabel: string;
  tokenPlaceholder: string;
  tokenHint: string;
  testSummary: string;
  scopes: string[];
  healthChecks: string[];
}

export const VENDOR_ADAPTERS: readonly VendorAdapter[] = [
  {
    id: "grafana",
    label: "Grafana",
    category: "Metrics & logs",
    description: "Read-only Prometheus metrics, Loki logs and alert metadata via a Grafana service account.",
    setupSupported: true,
    defaultName: "Local Grafana",
    urlPlaceholder: "http://localhost:3000",
    urlHint: "Base URL of your Grafana instance (for the local demo stack, use http://localhost:3000).",
    tokenLabel: "Service account token",
    tokenPlaceholder: "glsa_••••••••••••",
    tokenHint: "Viewer-scoped token. Stored write-only and never returned to the browser.",
    testSummary: "Runs a read-only test query to verify connectivity and permissions.",
    scopes: ["datasources:read", "metrics:query", "logs:query", "alerts:read"],
    healthChecks: ["HTTP endpoint reachability", "Service account token auth", "Prometheus & Loki probe"],
  },
  {
    id: "datadog",
    label: "Datadog",
    category: "Observability",
    description: "Read-only metrics, APM traces, logs, and monitor states across Datadog sites.",
    setupSupported: true,
    defaultName: "Datadog Production",
    urlPlaceholder: "https://api.datadoghq.com",
    urlHint: "Datadog regional API base URL (US1, US3, EU1).",
    tokenLabel: "API & Application key",
    tokenPlaceholder: "dd_app_••••••••••••",
    tokenHint: "Read-only observability keys scoped to logs_read_data and metrics_read.",
    testSummary: "Verifies read-only metric and monitor query access.",
    scopes: ["metrics_read", "logs_read_data", "monitors_read", "apm_read"],
    healthChecks: ["Datadog API validate", "Monitor list query", "Log search probe"],
  },
  {
    id: "pagerduty",
    label: "PagerDuty",
    category: "Incident & On-call",
    description: "On-call schedules, escalation policies, active incidents, and ack/resolve sync.",
    setupSupported: true,
    defaultName: "PagerDuty SRE",
    urlPlaceholder: "https://api.pagerduty.com",
    urlHint: "PagerDuty REST API endpoint.",
    tokenLabel: "REST API token",
    tokenPlaceholder: "u+••••••••••••",
    tokenHint: "Read-only token for schedules and incident metadata.",
    testSummary: "Verifies PagerDuty schedules and incidents read access.",
    scopes: ["incidents:read", "schedules:read", "oncalls:read", "services:read"],
    healthChecks: ["REST API auth check", "Active on-call schedule fetch", "Webhook signature check"],
  },
  {
    id: "aws",
    label: "AWS",
    category: "Cloud & Infra",
    description: "CloudWatch metrics/logs, ECS/EKS status, and IAM-scoped read-only resource inspection.",
    setupSupported: true,
    defaultName: "AWS Prod Read-Only",
    urlPlaceholder: "https://sts.us-east-1.amazonaws.com",
    urlHint: "Regional STS or CloudWatch endpoint URL.",
    tokenLabel: "IAM Role ARN / External ID token",
    tokenPlaceholder: "arn:aws:iam::123456789012:role/CinipalReadOnly",
    tokenHint: "Least-privilege ReadOnlyAccess role assumed with short-lived STS credentials.",
    testSummary: "Verifies STS AssumeRole and CloudWatch read probe.",
    scopes: ["cloudwatch:GetMetricData", "logs:FilterLogEvents", "eks:DescribeCluster", "ecs:DescribeServices"],
    healthChecks: ["STS AssumeRole handshake", "CloudWatch metrics probe", "IAM scope audit"],
  },
  {
    id: "kubernetes",
    label: "Kubernetes",
    category: "Container Orchestration",
    description: "Pod events, rollout history, container logs, and resource utilization per cluster.",
    setupSupported: true,
    defaultName: "prod-us-east-1 EKS",
    urlPlaceholder: "https://k8s-api.internal.example:6443",
    urlHint: "Kubernetes API server endpoint reachable from Cinipal gateway.",
    tokenLabel: "ServiceAccount bearer token",
    tokenPlaceholder: "eyJhbGciOiJSUzI1NiIs••••",
    tokenHint: "ClusterRole bound to read-only pods, events, deployments, and logs.",
    testSummary: "Verifies API server healthz and read-only namespace listing.",
    scopes: ["pods:get,list,watch", "pods/log:get", "events:list", "deployments:get,list"],
    healthChecks: ["API server /readyz", "RBAC SelfSubjectAccessReview", "Pod log stream probe"],
  },
  {
    id: "github",
    label: "GitHub",
    category: "Source control",
    description: "Read-only commits, deployments, workflow runs, and pull requests for change correlation.",
    setupSupported: true,
    defaultName: "GitHub",
    urlPlaceholder: "https://github.com",
    urlHint: "GitHub or GitHub Enterprise base URL.",
    tokenLabel: "Personal access token",
    tokenPlaceholder: "github_pat_••••••••••••",
    tokenHint: "Read-only repository contents, deployments, and pull requests token.",
    testSummary: "Verifies repository and deployment read access.",
    scopes: ["contents:read", "deployments:read", "pull_requests:read", "actions:read"],
    healthChecks: ["GitHub App / PAT auth", "Org repo list access", "Deployment history probe"],
  },
  {
    id: "slack",
    label: "Slack",
    category: "ChatOps",
    description: "Incident channels, alert routing, @Cinipal Q&A, and interactive approval buttons.",
    setupSupported: true,
    defaultName: "Slack Workspace",
    urlPlaceholder: "https://slack.com",
    urlHint: "Slack workspace base URL.",
    tokenLabel: "Bot token",
    tokenPlaceholder: "xoxb-••••••••••••",
    tokenHint: "Socket Mode workspace bot token with channels:read and chat:write.",
    testSummary: "Verifies Slack auth.test and channel membership.",
    scopes: ["channels:read", "channels:manage", "chat:write", "reactions:write"],
    healthChecks: ["auth.test workspace check", "Socket Mode connection", "Incident hub post check"],
  },
  {
    id: "sentry",
    label: "Sentry",
    category: "Error tracking",
    description: "Read-only issue groups, stack traces, breadcrumbs, and release health.",
    setupSupported: true,
    defaultName: "Sentry",
    urlPlaceholder: "https://sentry.io",
    urlHint: "Sentry instance URL.",
    tokenLabel: "Auth token",
    tokenPlaceholder: "sntrys_••••••••••••",
    tokenHint: "Read-only project, event, and release health token.",
    testSummary: "Verifies project and issue read access.",
    scopes: ["project:read", "event:read", "org:read", "releases:read"],
    healthChecks: ["Sentry API auth", "Project list query", "Latest issue stacktrace fetch"],
  },
  {
    id: "opsgenie",
    label: "Opsgenie",
    category: "Incident & On-call",
    description: "Alert feeds, on-call rotations, responder teams, and alert timeline enrichment.",
    setupSupported: true,
    defaultName: "Opsgenie EU",
    urlPlaceholder: "https://api.opsgenie.com",
    urlHint: "Opsgenie API URL (US or EU region).",
    tokenLabel: "GenieKey API token",
    tokenPlaceholder: "GenieKey ••••••••••••",
    tokenHint: "Read-only integration key for alerts and schedules.",
    testSummary: "Verifies Opsgenie alert and schedule read access.",
    scopes: ["alerts:read", "schedules:read", "teams:read"],
    healthChecks: ["GenieKey auth check", "On-call schedule fetch", "Alert feed probe"],
  },
];

const ADAPTER_BY_ID = new Map<string, VendorAdapter>(VENDOR_ADAPTERS.map((adapter) => [adapter.id, adapter]));

export function getVendorAdapter(vendor: string): VendorAdapter {
  return ADAPTER_BY_ID.get(vendor) ?? VENDOR_ADAPTERS[0]!;
}

export interface HealthMeta {
  label: string;
  tone: "healthy" | "stale" | "failed" | "revoked";
  summary: string;
}

export const HEALTH_META: Record<ConnectionHealth, HealthMeta> = {
  healthy: {
    label: "Healthy",
    tone: "healthy",
    summary: "Last read-only health check succeeded.",
  },
  stale: {
    label: "Stale",
    tone: "stale",
    summary: "Health check is overdue. Run a test to refresh status.",
  },
  failed: {
    label: "Failed",
    tone: "failed",
    summary: "Health check failed. Rotate the credential or check the endpoint.",
  },
  revoked: {
    label: "Revoked",
    tone: "revoked",
    summary: "Credentials were revoked. Queries using this connection are blocked.",
  },
};

export function formatRelativeTime(iso: string | null): string {
  if (!iso) return "Never checked";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const diffMs = Math.max(0, Date.now() - date.getTime());
  const minutes = Math.floor(diffMs / 60_000);
  if (minutes < 1) return "Just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

export function formatExactTime(iso: string | null): string | undefined {
  if (!iso) return undefined;
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : `${date.toISOString().replace("T", " ").slice(0, 19)} UTC`;
}
