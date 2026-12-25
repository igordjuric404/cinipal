import type { Connection, ConnectionHealth } from "../../api/connections";

export type VendorId = Connection["vendor"];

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
  tokenHint: string;
  testSummary: string;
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
    tokenHint: "Viewer-scoped token. Stored write-only and never returned to the browser.",
    testSummary: "Runs a read-only test query to verify connectivity and permissions.",
  },
  {
    id: "github",
    label: "GitHub",
    category: "Source control",
    description: "Read-only commits, deployments and pull requests for recent change correlation.",
    setupSupported: false,
    defaultName: "GitHub",
    urlPlaceholder: "https://github.com",
    urlHint: "GitHub or GitHub Enterprise base URL.",
    tokenLabel: "Personal access token",
    tokenHint: "Read-only repository token.",
    testSummary: "Verifies repository read access.",
  },
  {
    id: "sentry",
    label: "Sentry",
    category: "Error tracking",
    description: "Read-only issue groups, stack traces and release health.",
    setupSupported: false,
    defaultName: "Sentry",
    urlPlaceholder: "https://sentry.io",
    urlHint: "Sentry instance URL.",
    tokenLabel: "Auth token",
    tokenHint: "Read-only project and event token.",
    testSummary: "Verifies project read access.",
  },
  {
    id: "datadog",
    label: "Datadog",
    category: "Observability",
    description: "Read-only metrics, logs and monitor state.",
    setupSupported: false,
    defaultName: "Datadog",
    urlPlaceholder: "https://api.datadoghq.com",
    urlHint: "Datadog site API URL.",
    tokenLabel: "API and application key",
    tokenHint: "Read-only observability keys.",
    testSummary: "Verifies read-only metric query access.",
  },
  {
    id: "slack",
    label: "Slack",
    category: "ChatOps",
    description: "Incident channels, alerts and interactive approval workflows.",
    setupSupported: false,
    defaultName: "Slack",
    urlPlaceholder: "https://slack.com",
    urlHint: "Slack workspace URL.",
    tokenLabel: "Bot token",
    tokenHint: "Workspace bot token.",
    testSummary: "Verifies workspace auth.",
  },
];

const ADAPTER_BY_ID = new Map<VendorId, VendorAdapter>(VENDOR_ADAPTERS.map((adapter) => [adapter.id, adapter]));

export function getVendorAdapter(vendor: VendorId): VendorAdapter {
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
