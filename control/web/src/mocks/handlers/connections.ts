import type { Connection, NewConnection } from "../../api/connections";
import { ApiError } from "../../api/client";
import type {
  CustomMcpServer,
  SlackBehaviorConfig,
  WebhookConnectionKind,
  WebhookEndpoint,
  WebhookHealthCheckResult,
} from "../../pages/integrations/opsApi";
import { type Account, ORG_ID } from "../accounts";
import { db, nextId } from "../db";
import { all, invalid, notFound, route } from "../http";

const BASE = "/api/v1/connections";
const ADMIN = { permission: "connections.manage" } as const;

type StoredConnection = Connection & { org_id?: string };

const rowOrg = (row: StoredConnection): string => row.org_id ?? ORG_ID;
const callerOrg = (me: Account & { org_id?: string }): string => me.org_id ?? ORG_ID;

/** Strip internal fields and ensure no credential can ever be returned to the UI. */
function toPublicConnection(row: StoredConnection): Connection {
  return {
    id: row.id,
    vendor: row.vendor,
    name: row.name,
    url: row.url,
    access: row.access,
    health: row.health,
    last_checked_at: row.last_checked_at,
    last_error: row.last_error,
  };
}

function checkName(name: string | undefined): string {
  const clean = name?.trim() ?? "";
  if (!clean) throw invalid("Enter a connection name.");
  return clean;
}

function checkUrl(url: string | undefined): string {
  const clean = url?.trim() ?? "";
  if (!clean) throw invalid("Enter a URL.");
  let parsed: URL;
  try {
    parsed = new URL(clean);
  } catch {
    throw invalid("Enter a valid http:// or https:// URL.");
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw invalid("Enter a valid http:// or https:// URL.");
  }
  return clean;
}

/** A token that contains "bad" is refused, to build the failure states. Never echoes the token. */
function checkToken(token: string | undefined): void {
  if (!token?.trim()) throw invalid("Enter a token.");
  if (token.includes("bad")) throw invalid("Grafana refused the token (401).", 422);
}

function findInOrg(id: string | undefined, orgId: string): StoredConnection {
  const row = (db.connections as StoredConnection[]).find(
    (candidate) => candidate.id === id && rowOrg(candidate) === orgId,
  );
  if (!row) throw notFound("connection");
  return row;
}

function active(id: string | undefined, orgId: string): StoredConnection {
  const row = findInOrg(id, orgId);
  if (row.health === "revoked") throw new ApiError(409, "conflict", "This connection is revoked.");
  return row;
}

const healthy = () => ({ health: "healthy" as const, last_checked_at: new Date().toISOString(), last_error: null });

const customMcpServers: CustomMcpServer[] = [
  {
    id: "mcp-1",
    name: "internal-runbooks-mcp",
    url: "https://mcp.internal.example/runbooks",
    transport: "streamable_http",
    auth_mode: "bearer",
    status: "connected",
    tools_count: 8,
    last_checked_at: "2026-12-25T16:30:00Z",
  },
  {
    id: "mcp-2",
    name: "deploy-tracker-mcp",
    url: "https://mcp.internal.example/deploys/sse",
    transport: "sse",
    auth_mode: "header",
    status: "connected",
    tools_count: 5,
    last_checked_at: "2026-12-25T15:45:00Z",
  },
];

let mockTokenSeq = 1;
function makeMockWebhookToken(): string {
  const n = String(mockTokenSeq++).padStart(4, "0");
  return `cpwh_${n}_abcdefghijklmnopqrstuvwxyz01234567`;
}

function sourceToKind(source: WebhookEndpoint["source"], explicit?: WebhookConnectionKind): WebhookConnectionKind {
  if (explicit) return explicit;
  if (source === "grafana") return "grafana";
  if (source === "sentry") return "sentry";
  if (source === "cloudwatch") return "cloudwatch";
  if (source === "incident_channel") return "channel";
  return "generic";
}

const webhookEndpoints: WebhookEndpoint[] = [
  {
    id: "wh-1",
    name: "Grafana Alertmanager Primary",
    kind: "grafana",
    source: "grafana",
    endpoint_url: "https://cinipal.example.test/hooks/alerts/wh-1",
    channel_endpoint_url: "https://cinipal.example.test/hooks/channels/wh-1",
    token_prefix: "cpwh_9a4",
    token_created_at: "2026-12-20T09:00:00Z",
    created_at: "2026-12-20T09:00:00Z",
    disabled_at: null,
    auto_investigate: true,
    min_severity: "warning",
    deliveries_24h: 42,
    enabled: true,
    health_status: "healthy",
    last_health_at: "2026-12-25T16:15:00Z",
    last_health_errors: [],
  },
  {
    id: "wh-2",
    name: "PagerDuty Events v3",
    kind: "generic",
    source: "pagerduty",
    endpoint_url: "https://cinipal.example.test/hooks/alerts/wh-2",
    channel_endpoint_url: "https://cinipal.example.test/hooks/channels/wh-2",
    token_prefix: "cpwh_3f1",
    token_created_at: "2026-12-21T11:30:00Z",
    created_at: "2026-12-21T11:30:00Z",
    disabled_at: null,
    auto_investigate: true,
    min_severity: "critical",
    deliveries_24h: 11,
    enabled: true,
    health_status: null,
    last_health_at: null,
    last_health_errors: [],
  },
  {
    id: "wh-3",
    name: "Datadog Monitor Feed",
    kind: "generic",
    source: "datadog",
    endpoint_url: "https://cinipal.example.test/hooks/alerts/wh-3",
    channel_endpoint_url: "https://cinipal.example.test/hooks/channels/wh-3",
    token_prefix: "cpwh_7e0",
    token_created_at: "2026-12-19T14:00:00Z",
    created_at: "2026-12-19T14:00:00Z",
    disabled_at: "2026-12-24T08:00:00Z",
    auto_investigate: false,
    min_severity: "warning",
    deliveries_24h: 0,
    enabled: false,
    health_status: "unhealthy",
    last_health_at: "2026-12-24T07:55:00Z",
    last_health_errors: ["Missing or invalid required field: time"],
  },
];

let slackBehavior: SlackBehaviorConfig = {
  channel_prefix: "inc-",
  auto_create_incident_channel: true,
  auto_invite_oncall: true,
  reply_mode: "thread_only",
  auto_archive_hours: 48,
  channels: [
    {
      id: "ch-1",
      channel: "#incidents",
      type: "incident_hub",
      auto_investigate: true,
      post_runbook_draft: true,
    },
    {
      id: "ch-2",
      channel: "#inc-* (auto-created)",
      type: "dedicated_incident",
      auto_investigate: true,
      post_runbook_draft: true,
    },
    {
      id: "ch-3",
      channel: "#orders-sync-alerts",
      type: "service_triage",
      auto_investigate: true,
      post_runbook_draft: false,
    },
    {
      id: "ch-4",
      channel: "#sre-questions",
      type: "ask_only",
      auto_investigate: false,
      post_runbook_draft: false,
    },
  ],
};

export const handlers = [
  route("get", BASE, {}, ({ me }) => {
    const orgId = callerOrg(me);
    const items = (db.connections as StoredConnection[])
      .filter((row) => rowOrg(row) === orgId)
      .map(toPublicConnection);
    return all(items);
  }),
  route("post", BASE, { ...ADMIN, status: 201 }, async ({ me, body }) => {
    const orgId = callerOrg(me);
    const { vendor, name, url, token } = await body<NewConnection & { vendor: Connection["vendor"] }>();
    const cleanName = checkName(name);
    const cleanUrl = checkUrl(url);
    checkToken(token);
    const duplicate = (db.connections as StoredConnection[]).some(
      (candidate) => rowOrg(candidate) === orgId && candidate.name.toLowerCase() === cleanName.toLowerCase(),
    );
    if (duplicate) throw new ApiError(409, "conflict", "A connection with that name already exists.");
    const row: StoredConnection = {
      id: nextId("conn"),
      org_id: orgId,
      vendor: vendor || "grafana",
      name: cleanName,
      url: cleanUrl,
      access: "read_only",
      ...healthy(),
    };
    db.connections.push(row);
    return toPublicConnection(row);
  }),
  route("post", `${BASE}/:id/test`, ADMIN, ({ me, params }) => {
    const row = active(params.id, callerOrg(me));
    Object.assign(row, row.health === "failed" ? { last_checked_at: new Date().toISOString() } : healthy());
    return toPublicConnection(row);
  }),
  route("post", `${BASE}/:id/rotate`, ADMIN, async ({ me, params, body }) => {
    const row = active(params.id, callerOrg(me));
    checkToken((await body<{ token: string }>()).token);
    Object.assign(row, healthy());
    return toPublicConnection(row);
  }),
  route("post", `${BASE}/:id/revoke`, ADMIN, ({ me, params }) => {
    const row = findInOrg(params.id, callerOrg(me));
    Object.assign(row, { health: "revoked", last_error: null });
    return toPublicConnection(row);
  }),
  route("get", "/api/v1/integrations/mcp-servers", ADMIN, () => ({ items: customMcpServers })),
  route("post", "/api/v1/integrations/mcp-servers", { ...ADMIN, status: 201 }, async ({ body }) => {
    const payload = await body<{
      name: string;
      url: string;
      transport: "streamable_http" | "sse";
      auth_mode: "bearer" | "none" | "header";
    }>();
    const cleanName = checkName(payload.name);
    const cleanUrl = checkUrl(payload.url);
    const created: CustomMcpServer = {
      id: nextId("mcp"),
      name: cleanName,
      url: cleanUrl,
      transport: payload.transport || "streamable_http",
      auth_mode: payload.auth_mode || "bearer",
      status: "connected",
      tools_count: 6,
      last_checked_at: new Date().toISOString(),
    };
    customMcpServers.unshift(created);
    return created;
  }),
  route("post", "/api/v1/integrations/mcp-servers/:id/test", ADMIN, ({ params }) => {
    const server = customMcpServers.find((item) => item.id === params.id);
    if (!server) throw notFound("MCP server");
    server.status = "connected";
    server.last_checked_at = new Date().toISOString();
    return server;
  }),
  route("get", "/api/v1/alert-connections", ADMIN, () => ({
    items: webhookEndpoints.map((item) => ({ ...item })),
    next_cursor: null,
  })),
  route("get", "/api/v1/alert-connections/:id", ADMIN, ({ params }) => {
    const endpoint = webhookEndpoints.find((item) => item.id === params.id);
    if (!endpoint) throw notFound("alert connection");
    return { ...endpoint };
  }),
  route("post", "/api/v1/alert-connections", { ...ADMIN, status: 201 }, async ({ body }) => {
    const payload = await body<{
      name: string;
      source: WebhookEndpoint["source"];
      kind?: WebhookConnectionKind;
      auto_investigate: boolean;
      min_severity: WebhookEndpoint["min_severity"];
    }>();
    const cleanName = checkName(payload.name);
    const id = nextId("wh");
    const source = payload.source || "custom";
    const kind = sourceToKind(source, payload.kind);
    const token = makeMockWebhookToken();
    const now = new Date().toISOString();
    const alertUrl = `https://cinipal.example.test/hooks/alerts/${id}`;
    const channelUrl = `https://cinipal.example.test/hooks/channels/${id}`;
    const created: WebhookEndpoint = {
      id,
      name: cleanName,
      kind,
      source,
      endpoint_url: kind === "channel" ? channelUrl : alertUrl,
      channel_endpoint_url: channelUrl,
      token_prefix: token.slice(0, 8),
      token_created_at: now,
      created_at: now,
      disabled_at: null,
      auto_investigate: payload.auto_investigate ?? true,
      min_severity: payload.min_severity || "warning",
      deliveries_24h: 0,
      enabled: true,
      health_status: null,
      last_health_at: null,
      last_health_errors: [],
    };
    webhookEndpoints.unshift(created);
    return { ...created, token };
  }),
  route("put", "/api/v1/alert-connections/:id", ADMIN, async ({ params, body }) => {
    const endpoint = webhookEndpoints.find((item) => item.id === params.id);
    if (!endpoint) throw notFound("alert connection");
    const patch = await body<{ enabled?: boolean; auto_investigate?: boolean; min_severity?: WebhookEndpoint["min_severity"] }>();
    if (patch.enabled !== undefined) {
      endpoint.enabled = Boolean(patch.enabled);
      endpoint.disabled_at = endpoint.enabled ? null : new Date().toISOString();
    }
    if (patch.auto_investigate !== undefined) {
      endpoint.auto_investigate = Boolean(patch.auto_investigate);
    }
    if (patch.min_severity !== undefined) {
      endpoint.min_severity = patch.min_severity;
    }
    return { ...endpoint };
  }),
  route("post", "/api/v1/alert-connections/:id/rotate-token", ADMIN, ({ params }) => {
    const endpoint = webhookEndpoints.find((item) => item.id === params.id);
    if (!endpoint) throw notFound("alert connection");
    const token = makeMockWebhookToken();
    const now = new Date().toISOString();
    endpoint.token_prefix = token.slice(0, 8);
    endpoint.token_created_at = now;
    return { ...endpoint, token };
  }),
  route("post", "/api/v1/alert-connections/:id/test", ADMIN, async ({ params, body }): Promise<WebhookHealthCheckResult> => {
    const endpoint = webhookEndpoints.find((item) => item.id === params.id);
    if (!endpoint) throw notFound("alert connection");
    const now = new Date().toISOString();
    const raw = await body<{ payload?: unknown }>();
    let sample: unknown = raw && "payload" in raw ? raw.payload : raw;
    if (typeof sample === "string") {
      try {
        sample = JSON.parse(sample);
      } catch (err) {
        const errors = [`Invalid JSON: ${err instanceof Error ? err.message : "parse error"}`];
        endpoint.health_status = "unhealthy";
        endpoint.last_health_at = now;
        endpoint.last_health_errors = errors;
        return { ok: false, status: "unhealthy", errors, missing_fields: [], alerts: [], checked_at: now };
      }
    }
    const items =
      endpoint.kind === "grafana" && sample && typeof sample === "object" && Array.isArray((sample as { alerts?: unknown[] }).alerts)
        ? (sample as { alerts: unknown[] }).alerts
        : Array.isArray(sample)
          ? sample
          : sample && typeof sample === "object"
            ? [sample]
            : [];
    const first = items[0] as Record<string, unknown> | undefined;
    if (!first || typeof first !== "object") {
      const errors = ["Missing or invalid required field: id", "Missing or invalid required field: time", "Missing or invalid required field: action"];
      endpoint.health_status = "unhealthy";
      endpoint.last_health_at = now;
      endpoint.last_health_errors = errors;
      return { ok: false, status: "unhealthy", errors, missing_fields: ["id", "time", "action"], alerts: [], checked_at: now };
    }
    const missing: string[] = [];
    const rawId = endpoint.kind === "grafana" ? first.fingerprint ?? (first.labels as Record<string, unknown> | undefined)?.alertname : first.id;
    const rawTime = endpoint.kind === "grafana" ? first.startsAt ?? first.endsAt : first.time;
    const rawAction = String(endpoint.kind === "grafana" ? first.status ?? "" : first.action ?? "").toLowerCase();
    const actionMap: Record<string, "fire" | "warn" | "resolve"> = {
      fire: "fire",
      firing: "fire",
      warn: "warn",
      warning: "warn",
      resolve: "resolve",
      resolved: "resolve",
    };
    const mappedAction = actionMap[rawAction];
    if (!rawId || String(rawId).trim() === "") missing.push("id");
    if (typeof rawTime !== "string" || Number.isNaN(Date.parse(rawTime))) missing.push("time");
    if (!mappedAction) missing.push("action");
    if (missing.length > 0) {
      const errors = missing.map((f) => `Missing or invalid required field: ${f}`);
      endpoint.health_status = "unhealthy";
      endpoint.last_health_at = now;
      endpoint.last_health_errors = errors;
      return { ok: false, status: "unhealthy", errors, missing_fields: missing, alerts: [], checked_at: now };
    }
    endpoint.health_status = "healthy";
    endpoint.last_health_at = now;
    endpoint.last_health_errors = [];
    return {
      ok: true,
      status: "healthy",
      errors: [],
      missing_fields: [],
      alerts: [
        {
          id: String(rawId),
          source_id: String(rawId),
          fingerprint: String(first.fingerprint ?? rawId),
          action: mappedAction,
          time: new Date(String(rawTime)).toISOString(),
          labels: (first.labels as Record<string, unknown>) ?? {},
          annotations: (first.annotations as Record<string, unknown>) ?? {},
        },
      ],
      checked_at: now,
    };
  }),
  route("get", "/api/v1/integrations/slack-behavior", ADMIN, () => slackBehavior),
  route("put", "/api/v1/integrations/slack-behavior", ADMIN, async ({ body }) => {
    const next = await body<SlackBehaviorConfig>();
    slackBehavior = next;
    return slackBehavior;
  }),
];
