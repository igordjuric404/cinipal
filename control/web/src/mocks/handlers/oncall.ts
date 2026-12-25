import type {
  DigestSettings,
  EscalationVersion,
  OnCallIncident,
  OnCallRotation,
} from "../../pages/oncall/api";
import { db } from "../db";
import { find, invalid, route } from "../http";

interface OnCallStore {
  incidents: OnCallIncident[];
  rotation: OnCallRotation;
  versions: EscalationVersion[];
  digest: DigestSettings;
  seq: number;
}

const stores = new WeakMap<object, OnCallStore>();

function ago(minutes: number): string {
  return new Date(Date.now() - minutes * 60_000).toISOString();
}

function ahead(minutes: number): string {
  return new Date(Date.now() + minutes * 60_000).toISOString();
}

const V1_CRITERIA = `# Escalation Criteria v1
escalate:
  - severity == critical AND customer_impact == true
  - error_rate_pct > 5.0 FOR 5m
  - service IN [orders-sync, payment-webhook] AND p99_ms > 2000

auto_handle:
  - alert_name IN [OrderQueueBacklog, RedisEvictionsHigh] AND runbook_confidence >= 0.85
  - staging_only == true

suppress:
  - severity == info AND duration_min < 3
  - maintenance_window == active`;

const V2_CRITERIA = `# Escalation Criteria v2
escalate:
  - severity == critical AND customer_impact == true
  - error_rate_pct > 3.0 FOR 5m
  - service IN [orders-sync, payment-webhook, checkout-api] AND p99_ms > 1500
  - auto_remediation_attempts >= 2

auto_handle:
  - alert_name IN [OrderQueueBacklog, RedisEvictionsHigh, KubePodOOMKilled] AND runbook_confidence >= 0.80
  - staging_only == true

suppress:
  - severity == info AND duration_min < 5
  - alert_name == SyntheticProbeFlake AND regions_affected == 1
  - maintenance_window == active`;

const V3_CRITERIA = `# Escalation Criteria v3 (Production)
escalate:
  - severity == critical AND customer_impact == true
  - error_rate_pct > 2.5 FOR 5m
  - service IN [orders-sync, payment-webhook, checkout-api] AND p99_ms > 1200
  - auto_remediation_attempts >= 2
  - payment_webhook_5xx_pct > 1.5

auto_handle:
  - alert_name IN [OrderQueueBacklog, RedisEvictionsHigh, KubePodOOMKilled] AND runbook_confidence >= 0.80
  - known_runbook == true AND blast_radius == single_pod
  - staging_only == true

suppress:
  - severity == info AND duration_min < 5
  - alert_name IN [SyntheticProbeFlake, DevBatchTimeout] AND regions_affected <= 1
  - maintenance_window == active`;

function seedOnCallStore(): OnCallStore {
  const incidents: OnCallIncident[] = [
    {
      id: "oc-101",
      title: "StalePrices on orders-sync (>14m price lag)",
      service: "orders-sync",
      severity: "critical",
      decision: "escalated",
      status: "open",
      source: "Grafana",
      triggeredAt: ago(12),
      updatedAt: ago(4),
      responder: "igor@cinipal.dev",
      decisionReason:
        "Matched rule `severity == critical AND customer_impact == true`. Safe flag rollback requires human approval.",
      investigationId: "inv-1007",
      pagerNotes: [
        {
          id: "pn-1",
          author: "cinipal-oncall",
          text: "Root cause isolated to catalog-api v2.18.4 SKU payload bloat causing 412/s Redis evictions. Proposal posted in #inc-orders-prod.",
          createdAt: ago(6),
        },
      ],
    },
    {
      id: "oc-102",
      title: "PaymentWebhookFailures 502 spike on eu-central-1b",
      service: "payment-webhook",
      severity: "warning",
      decision: "escalated",
      status: "acknowledged",
      source: "PagerDuty",
      triggeredAt: ago(48),
      updatedAt: ago(22),
      responder: "priya@cinipal.dev",
      decisionReason:
        "Matched rule `payment_webhook_5xx_pct > 1.5` (peaked at 2.8% on AZ-b egress NAT).",
      investigationId: "inv-1005",
      pagerNotes: [
        {
          id: "pn-2",
          author: "priya@cinipal.dev",
          text: "Shifted 90% of egress away from AZ-b NAT gateway. Error rate down to 0.3%, monitoring for 15 more minutes.",
          createdAt: ago(22),
        },
      ],
    },
    {
      id: "oc-103",
      title: "OrderQueueBacklog exceeded 1,200 messages",
      service: "orders-sync",
      severity: "warning",
      decision: "auto_handled",
      status: "resolved",
      source: "Grafana",
      triggeredAt: ago(195),
      updatedAt: ago(181),
      responder: "Cinipal Autonomous",
      decisionReason:
        "Matched `auto_handle` rule (runbook confidence 94%). Scaled consumer replicas 8 -> 12 and verified drain in 14m.",
      investigationId: "inv-1006",
      pagerNotes: [
        {
          id: "pn-3",
          author: "cinipal-oncall",
          text: "Verified queue depth back to 14 messages and p99 latency under 180ms. No human page sent.",
          createdAt: ago(181),
        },
      ],
    },
    {
      id: "oc-104",
      title: "KubePodOOMKilled on analytics-worker (3 overnight restarts)",
      service: "eks-prod-eu",
      severity: "warning",
      decision: "auto_handled",
      status: "resolved",
      source: "Prometheus",
      triggeredAt: ago(510),
      updatedAt: ago(495),
      responder: "Cinipal Autonomous",
      decisionReason:
        "Matched `auto_handle` rule for non-customer-facing batch pod OOM. Summarized in #platform-k8s-ops catch-up.",
      investigationId: "inv-1001",
      pagerNotes: [],
    },
    {
      id: "oc-105",
      title: "SyntheticProbeFlake in ap-southeast-1 POP",
      service: "checkout-api",
      severity: "info",
      decision: "suppressed",
      status: "resolved",
      source: "Datadog",
      triggeredAt: ago(85),
      updatedAt: ago(83),
      responder: "Noise Filter",
      decisionReason:
        "Matched `suppress` rule `alert_name IN [SyntheticProbeFlake] AND regions_affected <= 1`; auto-cleared in 70s.",
      pagerNotes: [],
    },
    {
      id: "oc-106",
      title: "DevBatchTimeout during scheduled staging migration",
      service: "catalog-api",
      severity: "info",
      decision: "suppressed",
      status: "resolved",
      source: "Grafana",
      triggeredAt: ago(240),
      updatedAt: ago(238),
      responder: "Noise Filter",
      decisionReason: "Matched `suppress` rule `severity == info AND duration_min < 5` during staging window.",
      pagerNotes: [],
    },
  ];

  const rotation: OnCallRotation = {
    primary: "igor@cinipal.dev",
    secondary: "priya@cinipal.dev",
    shiftEndsAt: ahead(420),
    provider: "PagerDuty · Primary SRE",
  };

  const versions: EscalationVersion[] = [
    {
      version: 3,
      createdAt: ago(180),
      author: "igor@cinipal.dev",
      summary: "Tighten payment_webhook 5xx threshold to 1.5% and suppress DevBatchTimeout noise",
      content: V3_CRITERIA,
    },
    {
      version: 2,
      createdAt: ago(2880),
      author: "priya@cinipal.dev",
      summary: "Add checkout-api p99 escalation and auto-handle KubePodOOMKilled batch pods",
      content: V2_CRITERIA,
    },
    {
      version: 1,
      createdAt: ago(10080),
      author: "igor@cinipal.dev",
      summary: "Initial production escalation policy",
      content: V1_CRITERIA,
    },
  ];

  const digest: DigestSettings = {
    enabled: true,
    cadence: "shift_handoff",
    sendTimeUtc: "08:00",
    timezone: "Europe/Belgrade",
    slackChannel: "#oncall-handoff",
    sections: {
      escalatedSummary: true,
      autoHandledWins: true,
      suppressedNoise: true,
      mttrMetrics: true,
      openFollowUps: false,
    },
    lastSentAt: ago(580),
    updatedAt: ago(1440),
  };

  return { incidents, rotation, versions, digest, seq: 20 };
}

function getStore(): OnCallStore {
  let store = stores.get(db.chats);
  if (!store) {
    store = seedOnCallStore();
    stores.set(db.chats, store);
  }
  return store;
}

function computeCounts(incidents: OnCallIncident[]) {
  return {
    all: incidents.length,
    escalated: incidents.filter((i) => i.decision === "escalated").length,
    auto_handled: incidents.filter((i) => i.decision === "auto_handled").length,
    suppressed: incidents.filter((i) => i.decision === "suppressed").length,
    open: incidents.filter((i) => i.status !== "resolved").length,
  };
}

export const handlers = [
  route("get", "/api/v1/oncall/dashboard", {}, () => {
    const store = getStore();
    return {
      items: store.incidents,
      next_cursor: null,
      rotation: store.rotation,
      counts: computeCounts(store.incidents),
    };
  }),

  route("post", "/api/v1/oncall/incidents/:id/action", {}, async ({ params, body, me }) => {
    const store = getStore();
    const incident = find(store.incidents, params.id, "on-call incident");
    const { action } = await body<{ action: "acknowledge" | "resolve" | "reopen" }>();
    const now = new Date().toISOString();
    if (action === "acknowledge") {
      incident.status = "acknowledged";
      incident.responder = me.email;
    } else if (action === "resolve") {
      incident.status = "resolved";
    } else if (action === "reopen") {
      incident.status = "open";
    } else {
      throw invalid("Unknown incident action.");
    }
    incident.updatedAt = now;
    return incident;
  }),

  route("post", "/api/v1/oncall/incidents/:id/notes", { status: 201 }, async ({ params, body, me }) => {
    const store = getStore();
    const incident = find(store.incidents, params.id, "on-call incident");
    const { text } = await body<{ text: string }>();
    if (!text?.trim()) throw invalid("Pager note cannot be empty.");
    const now = new Date().toISOString();
    incident.pagerNotes.push({
      id: `pn-${++store.seq}`,
      author: me.email,
      text: text.trim(),
      createdAt: now,
    });
    incident.updatedAt = now;
    return incident;
  }),

  route("get", "/api/v1/oncall/escalation-criteria", {}, () => {
    const store = getStore();
    const latest = store.versions[0]!;
    return {
      currentVersion: latest.version,
      content: latest.content,
      versions: store.versions,
    };
  }),

  route("put", "/api/v1/oncall/escalation-criteria", {}, async ({ body, me }) => {
    const store = getStore();
    const { content, summary } = await body<{ content: string; summary: string }>();
    if (!content?.trim()) throw invalid("Escalation criteria content cannot be empty.");
    const nextVersion = (store.versions[0]?.version ?? 0) + 1;
    const entry: EscalationVersion = {
      version: nextVersion,
      createdAt: new Date().toISOString(),
      author: me.email,
      summary: summary?.trim() || `Updated escalation criteria to v${nextVersion}`,
      content: content.trim(),
    };
    store.versions.unshift(entry);
    return {
      currentVersion: entry.version,
      content: entry.content,
      versions: store.versions,
    };
  }),

  route("post", "/api/v1/oncall/escalation-criteria/restore", {}, async ({ body, me }) => {
    const store = getStore();
    const { version } = await body<{ version: number }>();
    const target = store.versions.find((v) => v.version === version);
    if (!target) throw invalid(`Version v${version} not found.`, 404);
    const nextVersion = (store.versions[0]?.version ?? 0) + 1;
    const restored: EscalationVersion = {
      version: nextVersion,
      createdAt: new Date().toISOString(),
      author: me.email,
      summary: `Restored from v${target.version}`,
      content: target.content,
    };
    store.versions.unshift(restored);
    return {
      currentVersion: restored.version,
      content: restored.content,
      versions: store.versions,
    };
  }),

  route("get", "/api/v1/oncall/digest", {}, () => {
    const store = getStore();
    return store.digest;
  }),

  route("put", "/api/v1/oncall/digest", {}, async ({ body }) => {
    const store = getStore();
    const patch = await body<Omit<DigestSettings, "lastSentAt" | "updatedAt">>();
    if (!patch.slackChannel?.trim()) throw invalid("Slack channel destination is required.");
    store.digest = {
      ...store.digest,
      ...patch,
      slackChannel: patch.slackChannel.trim(),
      updatedAt: new Date().toISOString(),
    };
    return store.digest;
  }),

  route("post", "/api/v1/oncall/digest/test", {}, () => {
    const store = getStore();
    const sentAt = new Date().toISOString();
    store.digest.lastSentAt = sentAt;
    return { sentAt, channel: store.digest.slackChannel };
  }),
];
