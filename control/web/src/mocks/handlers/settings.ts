import type {
  LimitStateItem,
  LimitsResponse,
  Preferences,
  Retention,
  SlackLinkCodeResponse,
  Usage,
  UsageActionRow,
  UsageTotals,
} from "../../api/settings";
import type { ChannelManagementSettings, ConnectorGatewaySummary } from "../../pages/settings/opsApi";
import { ACCOUNTS, ORG_ID } from "../accounts";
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
    "Raw evidence is deleted 24 hours after an investigation closes: log lines, metric values, full tool outputs and the agent session files of the incident are removed from the Cinipal database and agent volumes. An investigation closes when its incident is resolved or its Slack channel is archived.\n\nRedacted citation summaries, root causes and query details are kept after that, with no automatic expiry. Audit and Action History records are kept separately for 30 days.\n\nOther agent session state is removed after it has been idle for session_state_retention_days (default 7 days).\n\nWhat Cinipal learns (memories, wiki and tuning data) follows the learned_knowledge_retention setting. The default is keep: it stays until a person removes it. The other value, expire_after_days, records that learned knowledge should expire; automatic expiry is not yet enforced.\n\nMessages already posted to Slack follow the Slack workspace's own retention settings.",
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

const MOCK_LIMIT_STATES: LimitStateItem[] = [
  {
    org_id: ORG_ID,
    scope_type: "org",
    scope_id: ORG_ID,
    trigger_class: "human",
    window: "month",
    value: 500,
    label: "500",
    used: 312,
    window_start: "2026-12-01T00:00:00.000Z",
    resets_at: "2027-01-01T00:00:00.000Z",
    headroom: true,
    state: "ok",
    warning: null,
  },
  {
    org_id: ORG_ID,
    scope_type: "org",
    scope_id: ORG_ID,
    trigger_class: "auto",
    window: "month",
    value: 300,
    label: "300",
    used: 254,
    window_start: "2026-12-01T00:00:00.000Z",
    resets_at: "2027-01-01T00:00:00.000Z",
    headroom: true,
    state: "warning",
    warning: "84.7% of monthly automated investigation limit used.",
  },
  {
    org_id: ORG_ID,
    scope_type: "org",
    scope_id: ORG_ID,
    trigger_class: "human",
    window: "day",
    value: 40,
    label: "40",
    used: 18,
    window_start: "2026-12-25T00:00:00.000Z",
    resets_at: "2026-12-26T00:00:00.000Z",
    headroom: true,
    state: "ok",
    warning: null,
  },
  {
    org_id: ORG_ID,
    scope_type: "member",
    scope_id: ACCOUNTS.member.id,
    trigger_class: "human",
    window: "day",
    value: 15,
    label: "15",
    used: 6,
    window_start: "2026-12-25T00:00:00.000Z",
    resets_at: "2026-12-26T00:00:00.000Z",
    headroom: true,
    state: "ok",
    warning: null,
  },
  {
    org_id: ORG_ID,
    scope_type: "worker",
    scope_id: "worker-nightly-triage",
    trigger_class: "worker",
    window: "month",
    value: null,
    label: "Unlimited",
    used: 42,
    window_start: "2026-12-01T00:00:00.000Z",
    resets_at: "2027-01-01T00:00:00.000Z",
    headroom: true,
    state: "unlimited",
    warning: null,
  },
];

function makeActionRow(
  billable_action: UsageActionRow["billable_action"],
  units: number,
  input_tokens: number,
  output_tokens: number,
  cache_read_tokens: number,
  cache_write_tokens: number,
  num_turns: number,
  cost_usd: number | null,
): UsageActionRow {
  const total_tokens = input_tokens + output_tokens + cache_read_tokens + cache_write_tokens;
  const cost_available = cost_usd !== null;
  return {
    billable_action,
    units,
    input_tokens,
    output_tokens,
    cache_read_tokens,
    cache_write_tokens,
    total_tokens,
    num_turns,
    cost_usd,
    cost_basis: cost_available ? "reported" : "subscription",
    cost_available,
    cost_display: cost_available ? `$${cost_usd.toFixed(4)}` : "unavailable",
  };
}

function sumActions(rows: UsageActionRow[]): UsageTotals {
  const units = rows.reduce((acc, r) => acc + r.units, 0);
  const input_tokens = rows.reduce((acc, r) => acc + r.input_tokens, 0);
  const output_tokens = rows.reduce((acc, r) => acc + r.output_tokens, 0);
  const cache_read_tokens = rows.reduce((acc, r) => acc + r.cache_read_tokens, 0);
  const cache_write_tokens = rows.reduce((acc, r) => acc + r.cache_write_tokens, 0);
  const total_tokens = input_tokens + output_tokens + cache_read_tokens + cache_write_tokens;
  const num_turns = rows.reduce((acc, r) => acc + r.num_turns, 0);
  const allReported = rows.length > 0 && rows.every((r) => r.cost_available && r.cost_usd !== null);
  const cost_usd = allReported ? Number(rows.reduce((acc, r) => acc + (r.cost_usd ?? 0), 0).toFixed(6)) : null;
  return {
    units,
    input_tokens,
    output_tokens,
    cache_read_tokens,
    cache_write_tokens,
    total_tokens,
    num_turns,
    cost_usd,
    cost_basis: allReported ? "reported" : "subscription",
    cost_available: allReported,
    cost_display: cost_usd !== null ? `$${cost_usd.toFixed(4)}` : "unavailable",
  };
}

const ORG_USAGE_BY_ACTION: UsageActionRow[] = [
  makeActionRow("chat", 148, 1_120_000, 310_000, 420_000, 65_000, 296, 18.42),
  makeActionRow("task", 64, 640_000, 185_000, 210_000, 32_000, 128, 9.75),
  makeActionRow("investigation", 218, 2_890_000, 640_000, 1_150_000, 190_000, 654, 48.6),
  makeActionRow("incident", 94, 980_000, 240_000, 380_000, 58_000, 188, 15.3),
  makeActionRow("triage", 42, 310_000, 82_000, 110_000, 18_000, 84, 4.95),
];

const MEMBER_USAGE_BY_ACTION: UsageActionRow[] = [
  makeActionRow("chat", 34, 240_000, 68_000, 92_000, 14_000, 68, 4.12),
  makeActionRow("task", 12, 110_000, 32_000, 38_000, 6_000, 24, 1.85),
  makeActionRow("investigation", 48, 620_000, 140_000, 250_000, 42_000, 144, 10.75),
  makeActionRow("incident", 18, 185_000, 44_000, 70_000, 11_000, 36, 2.9),
  makeActionRow("triage", 9, 64_000, 17_000, 22_000, 4_000, 18, 1.05),
];

const MOCK_METERED_ROWS = [
  { user: { id: ACCOUNTS.admin.id, email: ACCOUNTS.admin.email }, investigations: 142, chats: 64, tokens: 4_820_000, cost_usd: 46.2 },
  { user: { id: ACCOUNTS.member.id, email: ACCOUNTS.member.email }, investigations: 87, chats: 34, tokens: 2_339_000, cost_usd: 20.67 },
  { user: { id: ACCOUNTS.other.id, email: ACCOUNTS.other.email }, investigations: 125, chats: 50, tokens: 3_111_000, cost_usd: 30.15 },
];

function buildMockUsage(scope: "org" | "me", userId: string): Usage {
  const by_action = scope === "org" ? ORG_USAGE_BY_ACTION : MEMBER_USAGE_BY_ACTION;
  const totals = sumActions(by_action);
  const limits =
    scope === "org"
      ? MOCK_LIMIT_STATES
      : MOCK_LIMIT_STATES.filter((l) => l.scope_type === "member" && l.scope_id === userId);
  const rows =
    scope === "org"
      ? MOCK_METERED_ROWS
      : MOCK_METERED_ROWS.filter((r) => r.user.id === userId);
  return {
    org_id: ORG_ID,
    source: "metered",
    timezone: "UTC",
    window: null,
    totals,
    by_action,
    allowance: {
      limit: 800,
      label: "800",
      used: 566,
      remaining: 234,
      used_pct: 70.8,
      window: "month",
      resets_at: "2027-01-01T00:00:00.000Z",
    },
    limits,
    warnings: limits.map((l) => l.warning).filter((w): w is string => Boolean(w)),
    rows,
  };
}

export const handlers = [
  route("get", "/api/v1/me/instructions", {}, ({ me }) => ({ body: db.personalInstructions[me.id] ?? "" })),
  route("put", "/api/v1/me/instructions", {}, async ({ me, body }) => {
    const next = await body<{ body: string }>();
    db.personalInstructions[me.id] = next.body;
    return next;
  }),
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
  route("get", "/api/v1/usage/me", {}, ({ me }): Usage => buildMockUsage("me", me.id)),
  route("get", "/api/v1/usage", { permission: "analytics.read" }, ({ me }): Usage => buildMockUsage("org", me.id)),
  route("get", "/admin/usage", { permission: "analytics.read" }, ({ me }): Usage => buildMockUsage("org", me.id)),
  route("get", "/admin/limits", { permission: "limits.manage" }, (): LimitsResponse => ({
    org_id: ORG_ID,
    timezone: "UTC",
    items: MOCK_LIMIT_STATES,
    warnings: MOCK_LIMIT_STATES.map((l) => l.warning).filter((w): w is string => Boolean(w)),
  })),
  route("get", "/api/v1/settings/retention", {}, () => RETENTION),
  route("get", "/api/v1/settings/channels", { permission: "connections.manage" }, () => channelSettings),
  route("put", "/api/v1/settings/channels", { permission: "connections.manage" }, async ({ body }) => {
    channelSettings = await body<ChannelManagementSettings>();
    return channelSettings;
  }),
  route("get", "/api/v1/settings/connectors/gateway", { permission: "connections.manage" }, () => CONNECTOR_GATEWAY),
  route("get", "/api/v1/slack/identity", { permission: "investigations.read_own" }, () => ({ items: [] })),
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
