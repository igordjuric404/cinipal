import type { Connection, NewConnection } from "../../api/connections";
import { ApiError } from "../../api/client";
import type {
  CustomMcpServer,
  SlackBehaviorConfig,
  WebhookEndpoint,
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

const webhookEndpoints: WebhookEndpoint[] = [
  {
    id: "wh-1",
    name: "Grafana Alertmanager Primary",
    source: "grafana",
    endpoint_url: "https://cinipal.example.test/api/v1/webhooks/wh-1/alert",
    signing_secret_hint: "whsec_••••9a4c",
    auto_investigate: true,
    min_severity: "warning",
    deliveries_24h: 42,
    enabled: true,
  },
  {
    id: "wh-2",
    name: "PagerDuty Events v3",
    source: "pagerduty",
    endpoint_url: "https://cinipal.example.test/api/v1/webhooks/wh-2/pd",
    signing_secret_hint: "whsec_••••3f1b",
    auto_investigate: true,
    min_severity: "critical",
    deliveries_24h: 11,
    enabled: true,
  },
  {
    id: "wh-3",
    name: "Datadog Monitor Feed",
    source: "datadog",
    endpoint_url: "https://cinipal.example.test/api/v1/webhooks/wh-3/dd",
    signing_secret_hint: "whsec_••••7e02",
    auto_investigate: false,
    min_severity: "warning",
    deliveries_24h: 0,
    enabled: false,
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
  route("get", "/api/v1/integrations/webhooks", ADMIN, () => ({ items: webhookEndpoints })),
  route("post", "/api/v1/integrations/webhooks", { ...ADMIN, status: 201 }, async ({ body }) => {
    const payload = await body<{
      name: string;
      source: WebhookEndpoint["source"];
      auto_investigate: boolean;
      min_severity: WebhookEndpoint["min_severity"];
    }>();
    const cleanName = checkName(payload.name);
    const id = nextId("wh");
    const created: WebhookEndpoint = {
      id,
      name: cleanName,
      source: payload.source || "custom",
      endpoint_url: `https://cinipal.example.test/api/v1/webhooks/${id}/ingest`,
      signing_secret_hint: "whsec_••••new1",
      auto_investigate: payload.auto_investigate ?? true,
      min_severity: payload.min_severity || "warning",
      deliveries_24h: 0,
      enabled: true,
    };
    webhookEndpoints.unshift(created);
    return created;
  }),
  route("put", "/api/v1/integrations/webhooks/:id", ADMIN, async ({ params, body }) => {
    const endpoint = webhookEndpoints.find((item) => item.id === params.id);
    if (!endpoint) throw notFound("webhook endpoint");
    const { enabled } = await body<{ enabled: boolean }>();
    endpoint.enabled = Boolean(enabled);
    return endpoint;
  }),
  route("get", "/api/v1/integrations/slack-behavior", ADMIN, () => slackBehavior),
  route("put", "/api/v1/integrations/slack-behavior", ADMIN, async ({ body }) => {
    const next = await body<SlackBehaviorConfig>();
    slackBehavior = next;
    return slackBehavior;
  }),
];
