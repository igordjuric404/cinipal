import type { Preferences, Retention, SlackLinkCodeResponse, Usage } from "../../api/settings";
import type { ChannelManagementSettings, ConnectorGatewaySummary } from "../../pages/settings/opsApi";
import { db } from "../db";
import { route } from "../http";

const DEFAULTS: Preferences = { timezone: "UTC", hour24: true };
const PREFS_STORAGE_KEY = "cinipal.mock.preferences.v1";

function isTestMode(): boolean {
  return import.meta.env.MODE === "test";
}

function loadPersistedPreferences(userId: string): Preferences | undefined {
  if (isTestMode() || typeof window === "undefined") return undefined;
  try {
    const raw = window.localStorage.getItem(PREFS_STORAGE_KEY);
    if (!raw) return undefined;
    const parsed = JSON.parse(raw) as Record<string, Preferences>;
    return parsed[userId];
  } catch {
    return undefined;
  }
}

function savePersistedPreferences(userId: string, prefs: Preferences): void {
  if (isTestMode() || typeof window === "undefined") return;
  try {
    const raw = window.localStorage.getItem(PREFS_STORAGE_KEY);
    const parsed = raw ? (JSON.parse(raw) as Record<string, Preferences>) : {};
    parsed[userId] = prefs;
    window.localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(parsed));
  } catch {
    // Ignore storage errors in restricted environments.
  }
}

const RETENTION: Retention = {
  statement:
    "Raw evidence is deleted 24 hours after an investigation closes. Summaries and query details stay. " +
    "Memories stay until a person removes them.",
  session_state_retention_days: 7,
  learned_knowledge_retention: "keep",
};

let channelSettings: ChannelManagementSettings = {
  workspace_name: "cinipal-sre.slack.com",
  socket_mode_status: "connected",
  incident_prefix: "inc-",
  default_hub_channel: "#incidents",
  auto_archive_after_hours: 48,
  invite_oncall_automatically: true,
  bindings: [
    {
      id: "bind-1",
      channel: "#incidents",
      service_scope: "All production services",
      routing_mode: "auto_investigate",
      post_runbook_draft: true,
      enabled: true,
    },
    {
      id: "bind-2",
      channel: "#orders-sync-alerts",
      service_scope: "orders-sync, inventory-cache",
      routing_mode: "auto_investigate",
      post_runbook_draft: true,
      enabled: true,
    },
    {
      id: "bind-3",
      channel: "#payments-oncall",
      service_scope: "payment-webhook, checkout-api",
      routing_mode: "triage_only",
      post_runbook_draft: false,
      enabled: true,
    },
    {
      id: "bind-4",
      channel: "#sre-questions",
      service_scope: "General Q&A (@Cinipal)",
      routing_mode: "ask_only",
      post_runbook_draft: false,
      enabled: true,
    },
  ],
};

const CONNECTOR_GATEWAY: ConnectorGatewaySummary = {
  gateway_version: "v0.9.4-m04",
  egress_mode: "Read-only by default · M03 write gate",
  credential_vault: "Envelope-encrypted KEK (write-only)",
  rotation_cadence_days: 90,
  write_gate_enforced: true,
  active_tunnels: [
    { id: "tun-1", name: "local-demo-lgtm", region: "docker-local", status: "online", latency_ms: 14 },
    { id: "tun-2", name: "prod-us-east-1-eks", region: "us-east-1", status: "online", latency_ms: 42 },
    { id: "tun-3", name: "eu-central-observability", region: "eu-central-1", status: "degraded", latency_ms: 186 },
  ],
};

export const handlers = [
  route("get", "/api/v1/me/preferences", {}, ({ me }) => {
    const stored = db.preferences[me.id] ?? loadPersistedPreferences(me.id);
    if (stored) {
      db.preferences[me.id] = stored;
      return stored;
    }
    return DEFAULTS;
  }),
  route("put", "/api/v1/me/preferences", {}, async ({ me, body }) => {
    const next = await body<Preferences>();
    db.preferences[me.id] = next;
    savePersistedPreferences(me.id, next);
    return next;
  }),
  route("get", "/api/v1/usage/me", {}, ({ me }): Usage => ({
    source: "not_metered",
    rows: db.usage.filter((row) => row.user.id === me.id),
  })),
  // The Admin rule: no separate permission name exists for usage in M04-02.
  route("get", "/api/v1/usage", { permission: "events.read" }, (): Usage => ({ source: "not_metered", rows: db.usage })),
  route("get", "/api/v1/settings/retention", {}, () => RETENTION),
  route("get", "/api/v1/settings/channels", { permission: "connections.manage" }, () => channelSettings),
  route("put", "/api/v1/settings/channels", { permission: "connections.manage" }, async ({ body }) => {
    channelSettings = await body<ChannelManagementSettings>();
    return channelSettings;
  }),
  route("get", "/api/v1/settings/connectors/gateway", { permission: "connections.manage" }, () => CONNECTOR_GATEWAY),
  route("post", "/api/v1/slack/link-code", { permission: "investigations.read_own" }, (): SlackLinkCodeResponse => {
    const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    const segment = (len: number) =>
      Array.from({ length: len }, () => alphabet[Math.floor(Math.random() * alphabet.length)]!).join("");
    const code = `CINIPAL-${segment(4)}-${segment(4)}`;
    return {
      code,
      expires_at: new Date(Date.now() + 10 * 60_000).toISOString(),
      command: `/cinipal link ${code}`,
    };
  }),
];
