import type { ActionActivity, ActionPolicy } from "../api/actions";
import type { ApprovalRequest } from "../api/approvals";
import type { Chat } from "../api/chats";
import type { Connection } from "../api/connections";
import type { Alert, Citation, InvestigationDetail } from "../api/investigations";
import type { ApiKey } from "../api/keys";
import type { KnowledgeFile, KnowledgeSource, MemoryProposal } from "../api/knowledge";
import type { Preferences, UsageRow } from "../api/settings";
import { ACCOUNTS, person } from "./accounts";

/** Synthetic data for every screen, held in memory. A page reload or resetDb() brings it back. */
export interface MockDb {
  investigations: InvestigationDetail[];
  /** `${user id}:${investigation id}`: who opened what. */
  views: Set<string>;
  citations: Citation[];
  alerts: Alert[];
  chats: (Chat & { owner: string })[];
  policies: ActionPolicy[];
  activity: ActionActivity[];
  approvals: ApprovalRequest[];
  connections: Connection[];
  keys: (ApiKey & { owner: string })[];
  files: KnowledgeFile[];
  proposals: MemoryProposal[];
  sources: KnowledgeSource[];
  preferences: Record<string, Preferences>;
  personalInstructions: Record<string, string>;
  usage: UsageRow[];
}

const { admin, member, other } = ACCOUNTS;

export function createDb(now = Date.now()): MockDb {
  const ago = (minutes: number) => new Date(now - minutes * 60_000).toISOString();

  const investigation = (
    row: Pick<InvestigationDetail, "id" | "title" | "status" | "source"> & Partial<InvestigationDetail>,
  ): InvestigationDetail => ({
    service: "orders-sync",
    started_by: null,
    alert_id: null,
    created_at: ago(60),
    closed_at: null,
    theories: [],
    evidence: [],
    report: null,
    my_feedback: null,
    ...row,
  });

  return {
    investigations: [
      investigation({
        id: "inv-1007",
        title: "Order queue backlog keeps growing",
        status: "running",
        source: "alert",
        started_by: person(admin),
        alert_id: "alert-3",
        created_at: ago(4),
        theories: [
          { id: "th-1", statement: "The queue consumer stopped reading", status: "testing", evidence_ids: ["ev-1"] },
          { id: "th-2", statement: "Order volume rose above normal", status: "ruled_out", evidence_ids: ["ev-2"] },
        ],
        evidence: [
          {
            id: "ev-1",
            source: "loki",
            summary: "No consumer log line for 11 minutes",
            query: '{service_name="orders-sync"} |= "consumer"',
            observed_at: ago(3),
          },
          {
            id: "ev-2",
            source: "prometheus",
            summary: "Order rate is 42 per minute, the same as yesterday",
            query: "rate(orders_received_total[5m]) * 60",
            observed_at: ago(2),
          },
        ],
      }),
      investigation({
        id: "inv-1006",
        title: "Stale prices for supplier northwind",
        status: "completed",
        source: "alert",
        started_by: person(member),
        alert_id: "alert-1",
        created_at: ago(95),
        closed_at: ago(88),
        theories: [
          { id: "th-3", statement: "The price cache was not rebuilt", status: "confirmed", evidence_ids: ["ev-3", "ev-4"] },
          { id: "th-4", statement: "The supplier feed is down", status: "ruled_out", evidence_ids: ["ev-5"] },
        ],
        evidence: [
          {
            id: "ev-3",
            source: "prometheus",
            summary: "Price age reached 47 minutes; the limit is 15",
            query: 'max(price_age_seconds{supplier="northwind"}) / 60',
            observed_at: ago(93),
          },
          {
            id: "ev-4",
            source: "loki",
            summary: "The cache rebuild failed at the last deploy",
            query: '{service_name="orders-sync"} |= "price cache"',
            observed_at: ago(92),
          },
          {
            id: "ev-5",
            source: "loki",
            summary: "The supplier feed answered 200 on every call",
            query: '{service_name="orders-sync"} |= "northwind" |= "status=200"',
            observed_at: ago(91),
          },
        ],
        report: {
          markdown:
            "## Root cause\n\nThe price cache for **northwind** was not rebuilt after the last deploy [1]. " +
            "Prices were 47 minutes old [2].\n\n## Fix\n\nRebuild the price cache.\n",
          citations: [
            { id: "cit-1", label: "1", title: "Cache rebuild failure in the service log" },
            { id: "cit-2", label: "2", title: "Price age by supplier" },
          ],
        },
        my_feedback: "up",
      }),
      investigation({
        id: "inv-1005",
        title: "Weekly check of payment callbacks",
        service: "payment-webhook",
        status: "completed",
        source: "worker",
        created_at: ago(60 * 9),
        closed_at: ago(60 * 9 - 6),
        report: { markdown: "All payment callbacks passed the signature check this week.\n", citations: [] },
      }),
      investigation({
        id: "inv-1004",
        title: "Why did checkout slow down on Tuesday?",
        status: "failed",
        source: "manual",
        started_by: person(other),
        created_at: ago(60 * 26),
        closed_at: ago(60 * 26 - 3),
      }),
      ...Array.from({ length: 24 }, (_, index) =>
        investigation({
          id: `inv-${1003 - index}`,
          title: index % 2 ? "Payment callbacks rejected" : "Order sync error rate above 5%",
          service: index % 2 ? "payment-webhook" : "orders-sync",
          status: "completed",
          source: index % 3 ? "alert" : "slack",
          started_by: person([admin, member, other][index % 3]!),
          created_at: ago(60 * 24 * (index + 2)),
          closed_at: ago(60 * 24 * (index + 2) - 8),
        }),
      ),
    ],
    views: new Set(),
    citations: [
      {
        id: "cit-1",
        investigation_id: "inv-1006",
        source: "loki",
        query: '{service_name="orders-sync"} |= "price cache"',
        result_hash: "9f2c41d07ab3e6685c1f",
        summary: "The cache rebuild failed at the last deploy",
        range_start: ago(150),
        range_end: ago(90),
      },
      {
        id: "cit-2",
        investigation_id: "inv-1006",
        source: "prometheus",
        query: 'max(price_age_seconds{supplier="northwind"}) / 60',
        result_hash: "41be07c9d2f85a3310ea",
        summary: "Price age reached 47 minutes; the limit is 15",
        range_start: ago(150),
        range_end: ago(90),
      },
    ],
    alerts: [
      { id: "alert-3", name: "OrderQueueBacklog", service: "orders-sync", severity: "critical", state: "firing", started_at: ago(6), investigation_id: "inv-1007" },
      { id: "alert-2", name: "PaymentWebhookFailures", service: "payment-webhook", severity: "warning", state: "firing", started_at: ago(12), investigation_id: null },
      { id: "alert-1", name: "StalePrices", service: "orders-sync", severity: "warning", state: "resolved", started_at: ago(97), investigation_id: "inv-1006" },
    ],
    chats: [],
    policies: [
      { action: "query_logs", title: "Query logs", connection: "Grafana", access: "read", policy: "always_allow", required_permissions: ["investigations.run"] },
      { action: "rebuild_price_cache", title: "Rebuild the price cache", connection: "orders-sync", access: "write", policy: "needs_approval", required_permissions: ["actions.policy"] },
      { action: "restart_consumer", title: "Restart a queue consumer", connection: "orders-sync", access: "write", policy: "needs_approval", required_permissions: ["actions.policy"] },
      { action: "reload_signing_key", title: "Reload the signing key", connection: "payment-webhook", access: "write", policy: "needs_approval", required_permissions: ["actions.policy"] },
      { action: "disable_flag", title: "Turn off a feature flag", connection: "orders-sync", access: "write", policy: "blocked", required_permissions: ["actions.policy"] },
    ],
    approvals: [{
      id: "prop-1",
      action: "restart_worker_pool",
      tool_id: "restart_worker_pool",
      params: { pool: "orders-main" },
      target: "orders-sync",
      reason: "Workers are stalled.",
    }],
    activity: [
      { id: "prop-7", time: ago(1), integration: "orders-sync", action: "restart_consumer", investigation_id: "inv-1007", requested_by: member.email, status: "needs_approval", approver_id: null, outcome: null, denial_reason: null },
      { id: "prop-6", time: ago(3), integration: "orders-sync", action: "rebuild_price_cache", investigation_id: "inv-1007", requested_by: member.email, status: "running", approver_id: admin.email, outcome: null, denial_reason: null },
      { id: "prop-5", time: ago(90), integration: "orders-sync", action: "rebuild_price_cache", investigation_id: "inv-1006", requested_by: admin.email, status: "executed", approver_id: admin.email, outcome: "applied", denial_reason: null },
      { id: "prop-4", time: ago(91), integration: "orders-sync", action: "disable_flag", investigation_id: "inv-1006", requested_by: member.email, status: "blocked", approver_id: null, outcome: "not_applied", denial_reason: "missing_action_rights" },
      { id: "prop-3", time: ago(4400), integration: "payment-webhook", action: "reload_signing_key", investigation_id: "inv-1002", requested_by: other.email, status: "expired", approver_id: null, outcome: null, denial_reason: null },
      { id: "prop-2", time: ago(5800), integration: "orders-sync", action: "restart_consumer", investigation_id: "inv-1001", requested_by: admin.email, status: "failed", approver_id: admin.email, outcome: "failed", denial_reason: null },
      { id: "prop-1", time: ago(5900), integration: "orders-sync", action: "restart_consumer", investigation_id: "inv-1001", requested_by: other.email, status: "dismissed", approver_id: admin.email, outcome: "not_applied", denial_reason: null },
    ],
    connections: [
      { id: "conn-1", vendor: "grafana", name: "Grafana", url: "http://localhost:3000", access: "read_only", health: "healthy", last_checked_at: ago(2), last_error: null },
      { id: "conn-2", vendor: "github", name: "GitHub", url: "https://github.com", access: "read_only", health: "stale", last_checked_at: ago(60 * 30), last_error: null },
      { id: "conn-3", vendor: "sentry", name: "Sentry", url: "https://sentry.example.test", access: "read_only", health: "failed", last_checked_at: ago(8), last_error: "The token was refused (401)." },
    ],
    keys: [
      { id: "key-1", owner: admin.id, kind: "personal", prefix: "nk_perso", created_at: ago(60 * 24 * 12), last_used_at: ago(35), revoked_at: null },
      { id: "key-2", owner: member.id, kind: "mcp", prefix: "nk_mcp_4", created_at: ago(60 * 24 * 3), last_used_at: null, revoked_at: null },
    ],
    files: [
      { id: "kf-1", path: "services/orders-sync.md", kind: "service", title: "orders-sync", updated_at: ago(60 * 24 * 20), updated_by: admin.email },
      { id: "kf-2", path: "runbooks/stale-prices.md", kind: "runbook", title: "Stale prices on orders-sync", updated_at: ago(60 * 24 * 6), updated_by: member.email },
      { id: "kf-3", path: "runbooks/webhook-signing-key.md", kind: "runbook", title: "Payment callbacks fail the signature check", updated_at: ago(60 * 24 * 40), updated_by: admin.email },
      { id: "kf-4", path: "incidents/2026-11-06-stale-prices.md", kind: "incident", title: "Stale prices, 6 Nov 2026", updated_at: ago(60 * 24 * 49), updated_by: other.email },
    ],
    proposals: [
      { id: "mem-1", text: "After a deploy, rebuild the northwind price cache before you check the supplier feed.", investigation_id: "inv-1006", status: "pending", reviewed_by: null, created_at: ago(87) },
      { id: "mem-2", text: "Payment callbacks fail for about one minute when the signing key rotates.", investigation_id: "inv-1002", status: "approved", reviewed_by: person(admin), created_at: ago(4300) },
    ],
    sources: [
      { id: "src-1", name: "Confluence", enabled: true },
      { id: "src-2", name: "Notion", enabled: false },
    ],
    preferences: {},
    personalInstructions: {},
    usage: [admin, member, other].map((account) => ({ user: person(account), investigations: 0, chats: 0, tokens: 0 })),
  };
}

export let db = createDb();

export function resetDb(): void {
  db = createDb();
}

let counter = 2000;
export const nextId = (prefix: string) => `${prefix}-${++counter}`;
