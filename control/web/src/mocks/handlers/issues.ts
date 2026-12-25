import type {
  IssueChatMessage,
  IssueDetail,
  IssueFollowUp,
  IssueSeverity,
  IssueStatus,
  IssueSummary,
  IssueTimelineEvent,
} from "../../pages/issues/api";
import { ACCOUNTS } from "../accounts";
import { db, type MockDb, nextId } from "../db";
import { all, find, invalid, route } from "../http";

const BASE = "/api/v1/issues";

const VALID_STATUSES: IssueStatus[] = ["open", "investigating", "fixing", "monitoring", "resolved"];

interface IssuesMockState {
  issues: IssueDetail[];
}

const stateByDb = new WeakMap<MockDb, IssuesMockState>();

function buildInitialState(): IssuesMockState {
  const now = Date.now();
  const ago = (minutes: number) => new Date(now - minutes * 60_000).toISOString();
  const ahead = (minutes: number) => new Date(now + minutes * 60_000).toISOString();
  const { admin, member } = ACCOUNTS;

  const issues: IssueDetail[] = [
    {
      id: "iss-101",
      key: "ISS-101",
      title: "Northwind supplier price cache goes cold after orders-sync deploys",
      summary:
        "Container restarts drop the in-memory warm-up flag, causing price_age_seconds to breach the 15-minute SLO until manual cache rebuild.",
      severity: "critical",
      status: "fixing",
      service: "orders-sync",
      owner: admin.email,
      investigation_count: 2,
      alert_count: 4,
      created_at: ago(60 * 5),
      updated_at: ago(8),
      linked_investigations: [
        { id: "inv-1006", title: "Northwind price cache stale after v2.14.3 rollout", status: "completed" },
        { id: "inv-1007", title: "Order queue backlog keeps growing", status: "running" },
      ],
      linked_alerts: [
        { id: "alert-1", name: "StalePrices (northwind)", severity: "critical", state: "firing" },
        { id: "alert-2", name: "OrdersSyncErrors", severity: "high", state: "resolved" },
        { id: "alert-3", name: "OrderQueueBacklog", severity: "critical", state: "firing" },
        { id: "alert-4", name: "PriceCacheMissRatioHigh", severity: "medium", state: "resolved" },
      ],
      stage_timestamps: {
        open: ago(60 * 5),
        investigating: ago(60 * 4 + 42),
        fixing: ago(95),
      },
      timeline: [
        {
          id: "evt-101-1",
          kind: "alert",
          title: "StalePrices fired on orders-sync",
          body: "price_age_seconds{supplier=\"northwind\"} reached 1,240s (threshold > 900s) across 4 replicas.",
          actor: "Grafana Alerting",
          timestamp: ago(60 * 5),
          meta: { severity: "critical", alert_state: "firing" },
        },
        {
          id: "evt-101-2",
          kind: "investigation",
          title: "Cinipal investigation inv-1006 completed",
          body: "Confirmed post-deploy cold cache: warm-up job was skipped when pods restarted without REDIS_WARMUP_ON_BOOT=true.",
          actor: "Cinipal",
          timestamp: ago(60 * 4 + 20),
          meta: { investigation_id: "inv-1006" },
        },
        {
          id: "evt-101-3",
          kind: "pr",
          title: "PR #418: Add Helm post-upgrade hook to warm price-cache",
          body: "Triggers rebuild_price_cache automatically before readiness probe passes on orders-sync deployments.",
          actor: admin.email,
          timestamp: ago(95),
          meta: {
            pr_number: 418,
            pr_repo: "cinipal/orders-sync",
            pr_state: "merged",
            pr_url: "https://github.com/cinipal/orders-sync/pull/418",
            diff_stats: "+64 / -12",
          },
        },
        {
          id: "evt-101-4",
          kind: "deploy",
          title: "Deployed orders-sync v2.14.4 to staging-eu-west-1",
          body: "Canary rollout succeeded with price_age_seconds staying under 38s through 3 rolling restarts.",
          actor: "GitHub Actions",
          timestamp: ago(42),
          meta: { deploy_env: "staging-eu-west-1", deploy_sha: "a9c31f4", deploy_state: "succeeded" },
        },
        {
          id: "evt-101-5",
          kind: "comment",
          title: "Promotion note before production rollout",
          body: "Staging canary looks clean. Waiting for peak EU checkout window to pass before promoting v2.14.4 to prod-eu-west-1.",
          actor: member.email,
          timestamp: ago(14),
        },
      ],
      chat: [
        {
          id: "ichat-101-1",
          role: "user",
          author: admin.email,
          content: "Did staging v2.14.4 eliminate the cold-cache spike during rolling restarts?",
          created_at: ago(30),
        },
        {
          id: "ichat-101-2",
          role: "assistant",
          author: "Cinipal",
          content:
            "Yes. Across all 3 rolling restarts in `staging-eu-west-1`, `price_age_seconds{supplier=\"northwind\"}` peaked at **38s** (well below the 900s threshold) and zero `StalePrices` alerts fired. Ready for production promotion once you approve.",
          created_at: ago(29),
          references: ["inv-1006", "PR #418", "staging-eu-west-1@a9c31f4"],
        },
      ],
      follow_ups: [
        {
          id: "fu-101-1",
          title: "Verify price_age_seconds stays < 60s for 24h after prod deploy",
          cadence: "Every 4 hours",
          destination: "Slack #commerce-oncall",
          enabled: true,
          next_run_at: ahead(90),
          last_result: "Passing (max 38s in staging)",
          created_by: admin.email,
        },
        {
          id: "fu-101-2",
          title: "Audit remaining supplier feeds for warm-up coverage",
          cadence: "Daily at 09:00 UTC",
          destination: "Email commerce-sre@cinipal.test",
          enabled: false,
          next_run_at: ahead(60 * 14),
          last_result: null,
          created_by: member.email,
        },
      ],
    },
    {
      id: "iss-102",
      key: "ISS-102",
      title: "Kafka consumer rebalance storms stall orders-sync-v2 intake",
      summary:
        "GC pauses > 8s cause group coordinator heartbeats to time out, triggering cascading partition revocations and growing queue lag.",
      severity: "high",
      status: "investigating",
      service: "kafka-orders",
      owner: member.email,
      investigation_count: 3,
      alert_count: 5,
      created_at: ago(60 * 11),
      updated_at: ago(22),
      linked_investigations: [
        { id: "inv-1007", title: "Order queue backlog keeps growing", status: "running" },
        { id: "inv-1005", title: "Partition 4 consumer lag spike on kafka-orders", status: "completed" },
        { id: "inv-1003", title: "Elevated GC pause times on orders-sync workers", status: "completed" },
      ],
      linked_alerts: [
        { id: "alert-3", name: "OrderQueueBacklog", severity: "critical", state: "firing" },
        { id: "alert-5", name: "KafkaConsumerRebalanceRate", severity: "high", state: "firing" },
      ],
      stage_timestamps: {
        open: ago(60 * 11),
        investigating: ago(60 * 9),
      },
      timeline: [
        {
          id: "evt-102-1",
          kind: "alert",
          title: "OrderQueueBacklog fired on kafka-orders",
          body: "orders_queue_depth crossed 1,420 messages (threshold 500) on consumer group orders-sync-v2.",
          actor: "Grafana Alerting",
          timestamp: ago(60 * 11),
          meta: { severity: "high", alert_state: "firing" },
        },
        {
          id: "evt-102-2",
          kind: "investigation",
          title: "Cinipal investigation inv-1007 started",
          body: "Correlating consumer heartbeat gaps with JVM G1GC pause logs and max.poll.interval.ms settings.",
          actor: "Cinipal",
          timestamp: ago(60 * 9),
          meta: { investigation_id: "inv-1007" },
        },
        {
          id: "evt-102-3",
          kind: "comment",
          title: "Heap profile captured from pod orders-sync-7f9b",
          body: "Attached allocation flamegraph — looks like batch deserialization holds 180MB buffers during bursts.",
          actor: member.email,
          timestamp: ago(35),
        },
      ],
      chat: [
        {
          id: "ichat-102-1",
          role: "assistant",
          author: "Cinipal",
          content:
            "I correlated 4 rebalance storms in the last 6 hours with `session.timeout.ms=10000` on `orders-sync-v2`. Raising `max.poll.records` down from 500 to 150 and bumping `session.timeout.ms` to 30000 should stabilize heartbeats.",
          created_at: ago(25),
          references: ["inv-1007", "kafka-orders"],
        },
      ],
      follow_ups: [
        {
          id: "fu-102-1",
          title: "Check Kafka consumer lag across all 12 partitions",
          cadence: "Every 2 hours",
          destination: "Slack #streaming-ops",
          enabled: true,
          next_run_at: ahead(55),
          last_result: "Lag at 610 msgs (elevated)",
          created_by: member.email,
        },
      ],
    },
    {
      id: "iss-103",
      key: "ISS-103",
      title: "Payment webhook HMAC rejections during PSP signing key rotation",
      summary:
        "External PSP rotates webhook secrets without dual-key overlap, causing 60 seconds of 401 rejections before Vault refresh completes.",
      severity: "medium",
      status: "monitoring",
      service: "payment-webhook",
      owner: admin.email,
      investigation_count: 1,
      alert_count: 2,
      created_at: ago(60 * 36),
      updated_at: ago(60 * 2),
      linked_investigations: [
        { id: "inv-1002", title: "Payment callbacks fail the signature check", status: "completed" },
      ],
      linked_alerts: [
        { id: "alert-6", name: "PaymentWebhookFailures", severity: "medium", state: "resolved" },
        { id: "alert-7", name: "Webhook401Burst", severity: "low", state: "resolved" },
      ],
      stage_timestamps: {
        open: ago(60 * 36),
        investigating: ago(60 * 35),
        fixing: ago(60 * 28),
        monitoring: ago(60 * 4),
      },
      timeline: [
        {
          id: "evt-103-1",
          kind: "alert",
          title: "PaymentWebhookFailures fired on payment-webhook",
          body: "HMAC signature rejection rate reached 14.2% for 75 seconds.",
          actor: "Grafana Alerting",
          timestamp: ago(60 * 36),
          meta: { severity: "medium", alert_state: "resolved" },
        },
        {
          id: "evt-103-2",
          kind: "pr",
          title: "PR #209: Support dual active+previous signing keys from Vault",
          body: "Verifies incoming HMAC against both current and previous key versions during a 5-minute rotation grace period.",
          actor: admin.email,
          timestamp: ago(60 * 20),
          meta: {
            pr_number: 209,
            pr_repo: "cinipal/payment-webhook",
            pr_state: "merged",
            pr_url: "https://github.com/cinipal/payment-webhook/pull/209",
            diff_stats: "+118 / -24",
          },
        },
        {
          id: "evt-103-3",
          kind: "deploy",
          title: "Deployed payment-webhook v1.9.2 to prod-eu-west-1",
          body: "Zero 401 rejections observed during simulated key rotation drill.",
          actor: "GitHub Actions",
          timestamp: ago(60 * 4),
          meta: { deploy_env: "prod-eu-west-1", deploy_sha: "4f1e88b", deploy_state: "succeeded" },
        },
      ],
      chat: [
        {
          id: "ichat-103-1",
          role: "assistant",
          author: "Cinipal",
          content:
            "Dual-key verification in `v1.9.2` has been running cleanly in production for 4 hours. Next scheduled PSP rotation is in 18 hours — I'll report back right after.",
          created_at: ago(60 * 2),
          references: ["PR #209", "prod-eu-west-1@4f1e88b"],
        },
      ],
      follow_ups: [
        {
          id: "fu-103-1",
          title: "Verify zero 401s across next scheduled PSP key rotation",
          cadence: "In 18 hours",
          destination: "Slack #payments-oncall",
          enabled: true,
          next_run_at: ahead(60 * 18),
          last_result: "Awaiting next rotation",
          created_by: admin.email,
        },
      ],
    },
    {
      id: "iss-104",
      key: "ISS-104",
      title: "Envoy upstream 504 timeouts on api-gateway during batch checkout",
      summary:
        "Merchant bulk-import calls exceed the 5s Envoy route timeout when orders-sync retries downstream cache lookups.",
      severity: "high",
      status: "open",
      service: "api-gateway",
      owner: member.email,
      investigation_count: 1,
      alert_count: 3,
      created_at: ago(60 * 2),
      updated_at: ago(18),
      linked_investigations: [
        { id: "inv-1004", title: "api-gateway p99 latency spike on /v2/orders/bulk", status: "completed" },
      ],
      linked_alerts: [
        { id: "alert-8", name: "Gateway504RateHigh", severity: "high", state: "firing" },
      ],
      stage_timestamps: {
        open: ago(60 * 2),
      },
      timeline: [
        {
          id: "evt-104-1",
          kind: "alert",
          title: "Gateway504RateHigh fired on api-gateway",
          body: "504 Gateway Timeout rate hit 3.8% on POST /v2/orders/bulk.",
          actor: "Grafana Alerting",
          timestamp: ago(60 * 2),
          meta: { severity: "high", alert_state: "firing" },
        },
      ],
      chat: [],
      follow_ups: [],
    },
    {
      id: "iss-105",
      key: "ISS-105",
      title: "Redis eviction warnings on price-cache during catalog full-sync",
      summary:
        "Temporary duplicate key prefixes during nightly catalog import pushed price-cache memory past 85% maxmemory threshold.",
      severity: "low",
      status: "resolved",
      service: "price-cache",
      owner: admin.email,
      investigation_count: 1,
      alert_count: 1,
      created_at: ago(60 * 72),
      updated_at: ago(60 * 26),
      linked_investigations: [
        { id: "inv-1001", title: "price-cache memory usage > 85% during nightly sync", status: "completed" },
      ],
      linked_alerts: [
        { id: "alert-9", name: "RedisMemoryHigh", severity: "low", state: "resolved" },
      ],
      stage_timestamps: {
        open: ago(60 * 72),
        investigating: ago(60 * 70),
        fixing: ago(60 * 60),
        monitoring: ago(60 * 48),
        resolved: ago(60 * 26),
      },
      timeline: [
        {
          id: "evt-105-1",
          kind: "alert",
          title: "RedisMemoryHigh fired on price-cache",
          body: "Memory utilization reached 87.4% during nightly catalog import.",
          actor: "Grafana Alerting",
          timestamp: ago(60 * 72),
          meta: { severity: "low", alert_state: "resolved" },
        },
        {
          id: "evt-105-2",
          kind: "deploy",
          title: "Deployed streaming key-swap importer to prod-eu-west-1",
          body: "Peak Redis memory dropped from 87.4% to 44.1% across two consecutive nightly imports.",
          actor: "GitHub Actions",
          timestamp: ago(60 * 48),
          meta: { deploy_env: "prod-eu-west-1", deploy_sha: "c82b10e", deploy_state: "succeeded" },
        },
      ],
      chat: [],
      follow_ups: [],
    },
  ];

  return { issues };
}

function getState(): IssuesMockState {
  let state = stateByDb.get(db);
  if (!state) {
    state = buildInitialState();
    stateByDb.set(db, state);
  }
  return state;
}

function toSummary(issue: IssueDetail): IssueSummary {
  return {
    id: issue.id,
    key: issue.key,
    title: issue.title,
    summary: issue.summary,
    severity: issue.severity,
    status: issue.status,
    service: issue.service,
    owner: issue.owner,
    investigation_count: issue.investigation_count,
    alert_count: issue.alert_count,
    created_at: issue.created_at,
    updated_at: issue.updated_at,
  };
}

function generateAssistantReply(issue: IssueDetail, prompt: string): { content: string; references: string[] } {
  const lower = prompt.toLowerCase();
  const refs = [issue.key, issue.service];
  if (issue.linked_investigations[0]) refs.push(issue.linked_investigations[0].id);

  if (lower.includes("metric") || lower.includes("deploy") || lower.includes("status")) {
    return {
      content: `Current status for **${issue.key}** (\`${issue.service}\`) is **${issue.status}**. There are ${issue.linked_alerts.filter((a) => a.state === "firing").length} firing alert(s) and ${issue.investigation_count} linked investigation(s). Latest telemetry shows steady error budgets with ${issue.follow_ups.filter((f) => f.enabled).length} active scheduled follow-up check(s).`,
      references: refs,
    };
  }
  if (lower.includes("customer") || lower.includes("update") || lower.includes("draft")) {
    return {
      content: `Draft stakeholder update for **${issue.key}**: "We identified the root cause affecting \`${issue.service}\` (${issue.summary.slice(0, 110)}). The issue is currently in **${issue.status}** and our engineering team is verifying recovery."`,
      references: refs,
    };
  }
  return {
    content: `Analyzed **${issue.key}** on \`${issue.service}\` (severity: **${issue.severity}**, stage: **${issue.status}**). Based on ${issue.timeline.length} timeline events and ${issue.investigation_count} linked investigation(s), the recommended next step is to verify alert clearance and advance the fix progress stepper once post-deploy checks stay green.`,
    references: refs,
  };
}

export const handlers = [
  route("get", BASE, {}, ({ query }) => {
    const severity = query.get("severity") as IssueSeverity | null;
    const status = query.get("status") as IssueStatus | null;
    const service = query.get("service");
    const q = query.get("q")?.trim().toLowerCase();

    const filtered = getState().issues.filter((issue) => {
      if (severity && issue.severity !== severity) return false;
      if (status && issue.status !== status) return false;
      if (service && issue.service !== service) return false;
      if (q) {
        const haystack = `${issue.key} ${issue.title} ${issue.summary} ${issue.service} ${issue.owner}`.toLowerCase();
        if (!haystack.includes(q)) return false;
      }
      return true;
    });

    return all(filtered.map(toSummary));
  }),

  route("get", `${BASE}/:id`, {}, ({ params }) => {
    return find(getState().issues, params.id, "issue");
  }),

  route("put", `${BASE}/:id/status`, {}, async ({ params, body, me }) => {
    const issue = find(getState().issues, params.id, "issue");
    const input = await body<{ status?: IssueStatus }>();
    if (!input.status || !VALID_STATUSES.includes(input.status)) {
      throw invalid("Invalid issue status.");
    }
    const prev = issue.status;
    issue.status = input.status;
    const now = new Date().toISOString();
    issue.updated_at = now;
    issue.stage_timestamps[input.status] = now;
    if (prev !== input.status) {
      issue.timeline.push({
        id: nextId("evt"),
        kind: "comment",
        title: `Status moved from ${prev} to ${input.status}`,
        body: `Updated fix progress stage to ${input.status}.`,
        actor: me.email,
        timestamp: now,
      });
    }
    return issue;
  }),

  route("post", `${BASE}/:id/comments`, { status: 201 }, async ({ params, body, me }) => {
    const issue = find(getState().issues, params.id, "issue");
    const input = await body<{ body?: string }>();
    const text = input.body?.trim();
    if (!text) throw invalid("Comment cannot be empty.");
    const now = new Date().toISOString();
    const event: IssueTimelineEvent = {
      id: nextId("evt"),
      kind: "comment",
      title: "Team comment",
      body: text,
      actor: me.email,
      timestamp: now,
    };
    issue.timeline.push(event);
    issue.updated_at = now;
    return event;
  }),

  route("post", `${BASE}/:id/chat`, { status: 201 }, async ({ params, body, me }) => {
    const issue = find(getState().issues, params.id, "issue");
    const input = await body<{ content?: string }>();
    const text = input.content?.trim();
    if (!text) throw invalid("Message cannot be empty.");
    const now = new Date().toISOString();
    const userMessage: IssueChatMessage = {
      id: nextId("ichat"),
      role: "user",
      author: me.email,
      content: text,
      created_at: now,
    };
    const reply = generateAssistantReply(issue, text);
    const assistantMessage: IssueChatMessage = {
      id: nextId("ichat"),
      role: "assistant",
      author: "Cinipal",
      content: reply.content,
      created_at: new Date(Date.now() + 500).toISOString(),
      references: reply.references,
    };
    issue.chat.push(userMessage, assistantMessage);
    issue.updated_at = assistantMessage.created_at;
    return { user_message: userMessage, assistant_message: assistantMessage };
  }),

  route("post", `${BASE}/:id/follow-ups`, { status: 201 }, async ({ params, body, me }) => {
    const issue = find(getState().issues, params.id, "issue");
    const input = await body<{ title?: string; cadence?: string; destination?: string }>();
    const title = input.title?.trim();
    const cadence = input.cadence?.trim() || "Every 4 hours";
    const destination = input.destination?.trim() || "Slack #incidents";
    if (!title) throw invalid("Follow-up title is required.");
    const followUp: IssueFollowUp = {
      id: nextId("fu"),
      title,
      cadence,
      destination,
      enabled: true,
      next_run_at: new Date(Date.now() + 2 * 60 * 60_000).toISOString(),
      last_result: null,
      created_by: me.email,
    };
    issue.follow_ups.unshift(followUp);
    issue.updated_at = new Date().toISOString();
    return followUp;
  }),

  route("put", `${BASE}/:id/follow-ups/:followUpId`, {}, async ({ params, body }) => {
    const issue = find(getState().issues, params.id, "issue");
    const followUp = find(issue.follow_ups, params.followUpId, "follow-up");
    const input = await body<{ enabled?: boolean }>();
    if (typeof input.enabled !== "boolean") throw invalid("enabled boolean is required.");
    followUp.enabled = input.enabled;
    issue.updated_at = new Date().toISOString();
    return followUp;
  }),

  route("post", `${BASE}/:id/follow-ups/:followUpId/delete`, {}, ({ params }) => {
    const issue = find(getState().issues, params.id, "issue");
    const idx = issue.follow_ups.findIndex((item) => item.id === params.followUpId);
    if (idx === -1) throw invalid("Follow-up not found.", 404);
    issue.follow_ups.splice(idx, 1);
    issue.updated_at = new Date().toISOString();
    return { deleted: true };
  }),
];

export function createIssueFromInvestigation(input: {
  investigationId: string;
  title: string;
  service: string;
  severity: "critical" | "warning" | "info";
  status: string;
  owner: string;
}): IssueDetail {
  const state = getState();
  const existing = state.issues.find((item) =>
    item.linked_investigations.some((inv) => inv.id === input.investigationId),
  );
  if (existing) return existing;

  const nowIso = new Date().toISOString();
  const id = nextId("iss");
  const nextNumber =
    state.issues.reduce((max, item) => {
      const m = /ISS-(\d+)/.exec(item.key);
      return m ? Math.max(max, Number.parseInt(m[1]!, 10)) : max;
    }, 100) + 1;
  const severity: IssueSeverity =
    input.severity === "critical" ? "critical" : input.severity === "warning" ? "high" : "medium";
  const created: IssueDetail = {
    id,
    key: `ISS-${nextNumber}`,
    title: input.title,
    summary: `Tracked from investigation ${input.investigationId} on ${input.service}.`,
    severity,
    status: "investigating",
    service: input.service,
    owner: input.owner,
    investigation_count: 1,
    alert_count: 0,
    created_at: nowIso,
    updated_at: nowIso,
    linked_investigations: [{ id: input.investigationId, title: input.title, status: input.status }],
    linked_alerts: [],
    stage_timestamps: { open: nowIso, investigating: nowIso },
    timeline: [
      {
        id: nextId("evt"),
        kind: "investigation",
        title: `Linked investigation ${input.investigationId}`,
        body: `Created issue from investigation "${input.title}".`,
        actor: input.owner,
        timestamp: nowIso,
        meta: { investigation_id: input.investigationId },
      },
    ],
    chat: [],
    follow_ups: [],
  };
  state.issues.unshift(created);
  return created;
}

export function unlinkInvestigationFromIssue(investigationId: string, issueId?: string): void {
  const state = getState();
  for (const issue of state.issues) {
    if (issueId && issue.id !== issueId) continue;
    const before = issue.linked_investigations.length;
    issue.linked_investigations = issue.linked_investigations.filter((inv) => inv.id !== investigationId);
    if (issue.linked_investigations.length !== before) {
      issue.investigation_count = issue.linked_investigations.length;
      issue.updated_at = new Date().toISOString();
    }
  }
}
