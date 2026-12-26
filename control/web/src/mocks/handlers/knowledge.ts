import type {
  AlertRuleOption,
  CreateKnowledgeFileInput,
  DashboardGuidanceItem,
  DiffLine,
  GuidanceDocument,
  KnowledgeFileDetail,
  KnowledgeSourceDetail,
  MemoryProposalWithDiff,
  ProposalDiff,
  SkillHeatmapCell,
  SkillItem,
  SkillTemplate,
  SkillsPayload,
  UpdateKnowledgeFileInput,
  WikiComment,
  WorldModelWiki,
} from "../../pages/knowledge/api";
import { ACCOUNTS, person } from "../accounts";
import { db, type MockDb, nextId } from "../db";
import { http, HttpResponse } from "msw";
import { all, find, invalid, notFound, route } from "../http";

const BASE = "/api/v1/knowledge";

interface ExtraKnowledgeState {
  fileDetails: Record<string, { content: string; linked_alert_rules: string[] }>;
  proposalDiffs: Record<string, ProposalDiff>;
  alertRules: AlertRuleOption[];
  guidance: GuidanceDocument;
  dashboards: DashboardGuidanceItem[];
  wiki: WorldModelWiki;
  skills: SkillsPayload;
  sourceMeta: Record<string, Omit<KnowledgeSourceDetail, "id" | "name" | "enabled">>;
  extraSources: KnowledgeSourceDetail[];
}

const extraByDb = new WeakMap<MockDb, ExtraKnowledgeState>();

function buildExtraState(): ExtraKnowledgeState {
  const now = Date.now();
  const ago = (minutes: number) => new Date(now - minutes * 60_000).toISOString();
  const { admin, member } = ACCOUNTS;

  const alertRules: AlertRuleOption[] = [
    { id: "rule-stale-prices", name: "StalePrices", service: "orders-sync", severity: "warning" },
    { id: "rule-orders-errors", name: "OrdersSyncErrors", service: "orders-sync", severity: "critical" },
    { id: "rule-queue-backlog", name: "OrderQueueBacklog", service: "orders-sync", severity: "critical" },
    { id: "rule-webhook-fail", name: "PaymentWebhookFailures", service: "payment-webhook", severity: "warning" },
  ];

  const fileDetails: Record<string, { content: string; linked_alert_rules: string[] }> = {
    "kf-1": {
      content: [
        "# orders-sync",
        "",
        "Synchronizes supplier catalog prices and processes incoming order queues.",
        "",
        "## Ownership",
        "- **Team:** Commerce Platform",
        "- **On-call:** `#commerce-oncall`",
        "- **Repository:** `github.com/cinipal/orders-sync`",
        "",
        "## Key Metrics",
        "- `price_age_seconds{supplier}` — alert fires when > 900s (15 min)",
        "- `orders_queue_depth` — alert fires when > 500 messages for 5 min",
        "",
        "## Dependencies",
        "- `price-cache` (Redis cluster)",
        "- `kafka-orders` (Order intake topic)",
        "- `northwind-feed` (External supplier HTTP API)",
      ].join("\n"),
      linked_alert_rules: [],
    },
    "kf-2": {
      content: [
        "# Stale prices on orders-sync",
        "",
        "Trigger: `StalePrices` alert when `price_age_seconds > 900`.",
        "",
        "## Triage Steps",
        "1. Check recent deploys to `orders-sync` in the last 2 hours.",
        "2. Inspect Loki logs for `{service_name=\"orders-sync\"} |= \"price cache\"`.",
        "3. Verify supplier feed HTTP status (`status=200`).",
        "",
        "## Remediation",
        "- Run `rebuild_price_cache` against `orders-sync`.",
        "- Confirm `price_age_seconds` drops below 60s within 2 minutes.",
      ].join("\n"),
      linked_alert_rules: ["StalePrices", "OrdersSyncErrors"],
    },
    "kf-3": {
      content: [
        "# Payment callbacks fail the signature check",
        "",
        "Trigger: `PaymentWebhookFailures` alert when HMAC verification fails > 5%.",
        "",
        "## Triage Steps",
        "1. Check whether the payment provider rotated its webhook signing secret.",
        "2. Inspect `{service_name=\"payment-webhook\"} |= \"signature\"` in Loki.",
        "",
        "## Remediation",
        "- Run `reload_signing_key` on `payment-webhook`.",
        "- Wait 60 seconds for in-flight retries to clear.",
      ].join("\n"),
      linked_alert_rules: ["PaymentWebhookFailures"],
    },
    "kf-4": {
      content: [
        "# Incident Note: Stale prices, 6 Nov 2026",
        "",
        "## Summary",
        "Northwind supplier prices stayed stale for 47 minutes following a deploy that cleared the in-memory cache warm-up flag.",
        "",
        "## Root Cause",
        "The cache rebuild worker did not trigger automatically after container restart.",
        "",
        "## Follow-ups",
        "- Added post-deploy cache warm-up check to `runbooks/stale-prices.md`.",
      ].join("\n"),
      linked_alert_rules: [],
    },
  };

  const proposalDiffs: Record<string, ProposalDiff> = {
    "mem-1": {
      target_path: "runbooks/stale-prices.md",
      additions: 3,
      deletions: 1,
      lines: [
        { type: "context", old_line: 4, new_line: 4, text: "## Triage Steps" },
        { type: "remove", old_line: 5, new_line: null, text: "1. Check supplier feed availability first." },
        {
          type: "add",
          old_line: null,
          new_line: 5,
          text: "1. Check recent deploys to `orders-sync`; if a deploy ran in the last 30m, rebuild the northwind price cache before checking the supplier feed.",
        },
        {
          type: "add",
          old_line: null,
          new_line: 6,
          text: "2. Confirm `price_age_seconds{supplier=\"northwind\"}` recovers within 2 minutes of cache rebuild.",
        },
        {
          type: "add",
          old_line: null,
          new_line: 7,
          text: "3. Only escalate to the Northwind vendor if supplier HTTP responses return non-200.",
        },
        { type: "context", old_line: 6, new_line: 8, text: "## Remediation" },
      ],
    },
    "mem-2": {
      target_path: "runbooks/webhook-signing-key.md",
      additions: 2,
      deletions: 0,
      lines: [
        { type: "context", old_line: 8, new_line: 8, text: "## Remediation" },
        { type: "context", old_line: 9, new_line: 9, text: "- Run `reload_signing_key` on `payment-webhook`." },
        {
          type: "add",
          old_line: null,
          new_line: 10,
          text: "- Expect ~60s of transient signature failures during key rotation before retries succeed.",
        },
        {
          type: "add",
          old_line: null,
          new_line: 11,
          text: "- Avoid paging Payments on-call unless failure rate remains > 1% after 3 minutes.",
        },
      ],
    },
  };

  const guidanceContent = [
    "# Cinipal.md — Organization Investigation Guidance",
    "",
    "## Core Triage Principles",
    "- Always correlate alert onset with deploys in the last 60 minutes before blaming external vendors.",
    "- Prefer read-only Prometheus and Loki verification before proposing any write remediation.",
    "- Cite exact PromQL and LogQL queries in every investigation report.",
    "",
    "## Escalation & Safety Rules",
    "- Never propose `disable_flag` automatically without an explicit Admin approval.",
    "- For `orders-sync` queue backlogs, check consumer heartbeat logs before restarting pods.",
    "",
    "## Service-Specific Notes",
    "- `payment-webhook` shares the `orders-sync` deployment image in staging; verify `service_name` label in Loki.",
  ].join("\n");

  const guidance: GuidanceDocument = {
    path: "Cinipal.md",
    content: guidanceContent,
    updated_at: ago(60 * 18),
    updated_by: admin.email,
    suggestions: [
      {
        id: "gsug-1",
        title: "Prioritize cache warm-up check after orders-sync deploys",
        rationale:
          "Learned from inv-1006: checking supplier feed first added 6 minutes of triage time when the root cause was an unbuilt price cache after deploy.",
        investigation_id: "inv-1006",
        status: "pending",
        target_section: "## Service-Specific Notes",
        before_snippet:
          "- `payment-webhook` shares the `orders-sync` deployment image in staging; verify `service_name` label in Loki.",
        after_snippet:
          "- `payment-webhook` shares the `orders-sync` deployment image in staging; verify `service_name` label in Loki.\n- On `StalePrices` alerts within 30m of a deploy, inspect `orders-sync` cache warm-up logs before testing `northwind-feed`.",
        diff: {
          target_path: "Cinipal.md",
          additions: 1,
          deletions: 0,
          lines: [
            { type: "context", old_line: 11, new_line: 11, text: "## Service-Specific Notes" },
            {
              type: "context",
              old_line: 12,
              new_line: 12,
              text: "- `payment-webhook` shares the `orders-sync` deployment image in staging; verify `service_name` label in Loki.",
            },
            {
              type: "add",
              old_line: null,
              new_line: 13,
              text: "- On `StalePrices` alerts within 30m of a deploy, inspect `orders-sync` cache warm-up logs before testing `northwind-feed`.",
            },
          ],
        },
        created_at: ago(45),
      },
      {
        id: "gsug-2",
        title: "Note 60s grace window during payment signing-key rotation",
        rationale:
          "Prevents noisy false-positive escalations when payment provider rotates webhook secrets.",
        investigation_id: "inv-1002",
        status: "pending",
        target_section: "## Escalation & Safety Rules",
        before_snippet: "- For `orders-sync` queue backlogs, check consumer heartbeat logs before restarting pods.",
        after_snippet:
          "- For `orders-sync` queue backlogs, check consumer heartbeat logs before restarting pods.\n- Allow a 60s retry window after `reload_signing_key` before escalating `PaymentWebhookFailures`.",
        diff: {
          target_path: "Cinipal.md",
          additions: 1,
          deletions: 0,
          lines: [
            { type: "context", old_line: 8, new_line: 8, text: "## Escalation & Safety Rules" },
            {
              type: "context",
              old_line: 9,
              new_line: 9,
              text: "- For `orders-sync` queue backlogs, check consumer heartbeat logs before restarting pods.",
            },
            {
              type: "add",
              old_line: null,
              new_line: 10,
              text: "- Allow a 60s retry window after `reload_signing_key` before escalating `PaymentWebhookFailures`.",
            },
          ],
        },
        created_at: ago(180),
      },
    ],
  };

  const dashboards: DashboardGuidanceItem[] = [
    {
      id: "dash-1",
      name: "Orders Sync — Golden Signals",
      provider: "grafana",
      url: "https://grafana.internal/d/orders-sync-golden/orders-sync",
      service: "orders-sync",
      summary:
        "Primary operational dashboard for orders-sync. Watch 'Price Cache Age by Supplier' and 'Kafka Consumer Lag' panels first during incidents; spikes above 15m indicate stalled cache rebuilds.",
      key_panels: ["Price Cache Age by Supplier", "Kafka Consumer Lag", "HTTP 5xx Rate", "Pod Restarts"],
      updated_at: ago(60 * 12),
      updated_by: admin.email,
    },
    {
      id: "dash-2",
      name: "Payments Webhook Verification",
      provider: "datadog",
      url: "https://app.datadoghq.com/dashboard/pay-whk-881/payment-webhooks",
      service: "payment-webhook",
      summary:
        "Tracks HMAC signature verification pass/fail ratio, provider callback latency p99, and key-rotation reload events. Correlate signature errors with secret-rotation annotations.",
      key_panels: ["Signature Pass Ratio", "Callback Latency p99", "Key Rotation Events"],
      updated_at: ago(60 * 36),
      updated_by: member.email,
    },
  ];

  const wiki: WorldModelWiki = {
    regeneration: {
      last_run_at: ago(22),
      duration_seconds: 48,
      pages_added: 1,
      pages_updated: 4,
      pages_removed: 0,
      status: "up_to_date",
    },
    nodes: [
      { id: "svc-gateway", service: "api-gateway", tier: "edge", health: "healthy", x: 90, y: 120 },
      { id: "svc-orders", service: "orders-sync", tier: "core", health: "degraded", x: 290, y: 70 },
      { id: "svc-webhook", service: "payment-webhook", tier: "core", health: "healthy", x: 290, y: 185 },
      { id: "svc-cache", service: "price-cache", tier: "data", health: "healthy", x: 510, y: 40 },
      { id: "svc-kafka", service: "kafka-orders", tier: "data", health: "degraded", x: 510, y: 120 },
      { id: "svc-pg", service: "postgres-primary", tier: "data", health: "healthy", x: 510, y: 205 },
      { id: "svc-northwind", service: "northwind-feed", tier: "external", health: "healthy", x: 700, y: 65 },
    ],
    edges: [
      { from: "svc-gateway", to: "svc-orders", protocol: "gRPC" },
      { from: "svc-gateway", to: "svc-webhook", protocol: "HTTPS" },
      { from: "svc-orders", to: "svc-cache", protocol: "Redis" },
      { from: "svc-orders", to: "svc-kafka", protocol: "Kafka" },
      { from: "svc-orders", to: "svc-northwind", protocol: "HTTP" },
      { from: "svc-webhook", to: "svc-pg", protocol: "SQL" },
      { from: "svc-webhook", to: "svc-kafka", protocol: "Kafka" },
    ],
    pages: [
      {
        id: "svc-orders",
        service: "orders-sync",
        title: "orders-sync",
        tier: "core",
        health: "degraded",
        owner: "Commerce Platform",
        auto_created: true,
        updated_at: ago(22),
        summary: "Ingests order events from Kafka and keeps supplier pricing fresh in Redis.",
        markdown: [
          "# orders-sync",
          "",
          "Core commerce worker responsible for consuming `orders.created` events from `kafka-orders` and refreshing supplier pricing in `price-cache`.",
          "",
          "## Runtime Architecture",
          "- Runs 4 stateless replicas behind `api-gateway` in `prod-eu-west-1`.",
          "- Pulls supplier catalog updates from `northwind-feed` every 5 minutes and writes hashed price tables to `price-cache`.",
          "- Consumer group `orders-sync-v2` commits offsets every 2 seconds.",
          "",
          "## Known Failure Modes",
          "- **Post-deploy cold cache:** Restarting pods without running the warm-up job causes `StalePrices` alerts after 15 minutes.",
          "- **Stalled consumer loop:** Long GC pauses or Kafka rebalance storms can stall partition consumption and trigger `OrderQueueBacklog`.",
          "",
          "## Telemetry & Runbooks",
          "- Primary alerts: `StalePrices`, `OrdersSyncErrors`, `OrderQueueBacklog`.",
          "- Linked runbook: `runbooks/stale-prices.md`.",
        ].join("\n"),
        depends_on: ["price-cache", "kafka-orders", "northwind-feed"],
        depended_by: ["api-gateway"],
        comments: [
          {
            id: "wcom-1",
            author: member.email,
            quote: "Restarting pods without running the warm-up job causes StalePrices alerts after 15 minutes.",
            body: "Confirmed in inv-1006. Let's make sure the Helm post-upgrade hook runs cache warm-up automatically.",
            created_at: ago(65),
          },
        ],
      },
      {
        id: "svc-webhook",
        service: "payment-webhook",
        title: "payment-webhook",
        tier: "core",
        health: "healthy",
        owner: "Payments Core",
        auto_created: true,
        updated_at: ago(22),
        summary: "Validates signed payment provider callbacks and records settlement state in Postgres.",
        markdown: [
          "# payment-webhook",
          "",
          "Receives asynchronous payment settlement callbacks from external PSPs via `api-gateway`.",
          "",
          "## Runtime Architecture",
          "- Verifies HMAC-SHA256 signatures using the active signing key loaded from Vault.",
          "- Persists idempotent webhook receipts in `postgres-primary` and publishes settlement events to `kafka-orders`.",
          "",
          "## Known Failure Modes",
          "- **Key rotation drift:** Provider key rotations cause ~60s of 401 signature rejections until `reload_signing_key` completes.",
        ].join("\n"),
        depends_on: ["postgres-primary", "kafka-orders"],
        depended_by: ["api-gateway"],
        comments: [],
      },
      {
        id: "svc-gateway",
        service: "api-gateway",
        title: "api-gateway",
        tier: "edge",
        health: "healthy",
        owner: "Edge Infrastructure",
        auto_created: true,
        updated_at: ago(22),
        summary: "Edge Envoy ingress terminating TLS, rate-limiting external traffic, and routing to internal services.",
        markdown: [
          "# api-gateway",
          "",
          "Edge ingress proxy routing external merchant API traffic to `orders-sync` and PSP webhooks to `payment-webhook`.",
          "",
          "## Runtime Architecture",
          "- Envoy 1.31 fleet across 3 availability zones.",
          "- Enforces 5s upstream timeout on `payment-webhook` and 15s on `orders-sync`.",
        ].join("\n"),
        depends_on: ["orders-sync", "payment-webhook"],
        depended_by: [],
        comments: [],
      },
      {
        id: "svc-cache",
        service: "price-cache",
        title: "price-cache",
        tier: "data",
        health: "healthy",
        owner: "Commerce Platform",
        auto_created: true,
        updated_at: ago(22),
        summary: "Redis 7 cluster storing normalized supplier price tables with 15-minute freshness SLO.",
        markdown: [
          "# price-cache",
          "",
          "Managed Redis cluster backing low-latency price lookups for `orders-sync`.",
          "",
          "## Key Characteristics",
          "- Memory utilization steady at 42% (16 GB max).",
          "- Keys prefixed with `price:v2:{supplier}` expire after 30 minutes.",
        ].join("\n"),
        depends_on: [],
        depended_by: ["orders-sync"],
        comments: [],
      },
      {
        id: "svc-kafka",
        service: "kafka-orders",
        title: "kafka-orders",
        tier: "data",
        health: "degraded",
        owner: "Streaming Platform",
        auto_created: true,
        updated_at: ago(22),
        summary: "Event bus carrying order intake and payment settlement topics.",
        markdown: [
          "# kafka-orders",
          "",
          "3-broker Kafka cluster hosting `orders.created` (12 partitions) and `payments.settled` (6 partitions).",
          "",
          "## Current Observations",
          "- Consumer lag on `orders-sync-v2` elevated during active investigation `inv-1007`.",
        ].join("\n"),
        depends_on: [],
        depended_by: ["orders-sync", "payment-webhook"],
        comments: [],
      },
      {
        id: "svc-pg",
        service: "postgres-primary",
        title: "postgres-primary",
        tier: "data",
        health: "healthy",
        owner: "Database Reliability",
        auto_created: true,
        updated_at: ago(22),
        summary: "Primary PostgreSQL 16 instance storing orders and payment webhook receipts.",
        markdown: [
          "# postgres-primary",
          "",
          "Primary transactional database with synchronous standby replica in `eu-west-1b`.",
          "",
          "## Connection Pooling",
          "- PgBouncer transaction pooling (max 400 client connections).",
        ].join("\n"),
        depends_on: [],
        depended_by: ["payment-webhook"],
        comments: [],
      },
      {
        id: "svc-northwind",
        service: "northwind-feed",
        title: "northwind-feed",
        tier: "external",
        health: "healthy",
        owner: "External Vendor",
        auto_created: true,
        updated_at: ago(22),
        summary: "Third-party supplier pricing feed polled by orders-sync every 5 minutes.",
        markdown: [
          "# northwind-feed",
          "",
          "External HTTPS catalog feed operated by Northwind Traders.",
          "",
          "## SLA & Quotas",
          "- Rate limit: 120 requests/minute per API key.",
          "- Historical uptime: 99.94% over the last 90 days.",
        ].join("\n"),
        depends_on: [],
        depended_by: ["orders-sync"],
        comments: [],
      },
    ],
  };

  const heatmapDays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const skillsList: SkillItem[] = [
    {
      id: "sk-1",
      name: "Price Cache Staleness Triage",
      slug: "price-cache-staleness-triage",
      description: "Correlates StalePrices alerts with recent deploys, Redis TTLs, and supplier feed HTTP codes.",
      source: "custom",
      source_url: null,
      tags: ["orders-sync", "redis", "prometheus"],
      instructions: [
        "# Price Cache Staleness Triage",
        "",
        "1. Query `max(price_age_seconds) by (supplier)` over the last 60m.",
        "2. Check deployment timestamps for `orders-sync`.",
        "3. Verify supplier feed responses in Loki before recommending `rebuild_price_cache`.",
      ].join("\n"),
      invocations_30d: 34,
      success_rate: 97,
      updated_at: ago(60 * 5),
      updated_by: admin.email,
    },
    {
      id: "sk-2",
      name: "Kafka Consumer Lag Forensics",
      slug: "kafka-consumer-lag-forensics",
      description: "Diagnoses stalled partition consumers, rebalance storms, and poison-pill messages.",
      source: "template",
      source_url: null,
      tags: ["kafka", "orders-sync", "loki"],
      instructions: [
        "# Kafka Consumer Lag Forensics",
        "",
        "1. Compare `rate(orders_received_total[5m])` against consumer commit rate.",
        "2. Search Loki for consumer heartbeat gaps > 60s.",
        "3. Propose `restart_consumer` only when partition ownership is stuck.",
      ].join("\n"),
      invocations_30d: 28,
      success_rate: 93,
      updated_at: ago(60 * 24 * 3),
      updated_by: member.email,
    },
    {
      id: "sk-3",
      name: "Webhook Signature Audit",
      slug: "webhook-signature-audit",
      description: "Separates provider key-rotation transients from spoofed or malformed webhook payloads.",
      source: "github",
      source_url: "https://github.com/cinipal/sre-skills/blob/main/skills/webhook-signature-audit.md",
      tags: ["payment-webhook", "security"],
      instructions: [
        "# Webhook Signature Audit",
        "",
        "1. Check Vault secret version change timestamps.",
        "2. Inspect 401 signature failure spikes by PSP header.",
        "3. Recommend `reload_signing_key` if secret version incremented.",
      ].join("\n"),
      invocations_30d: 19,
      success_rate: 100,
      updated_at: ago(60 * 24 * 7),
      updated_by: admin.email,
    },
  ];

  const skillTemplates: SkillTemplate[] = [
    {
      id: "tpl-1",
      name: "Prometheus Spike Triage",
      slug: "prometheus-spike-triage",
      category: "Observability",
      description: "Isolates sudden p99 latency or error-rate spikes by label cardinality and deploy SHA.",
      tags: ["prometheus", "latency", "triage"],
      instructions: [
        "# Prometheus Spike Triage",
        "",
        "1. Group error rate by `service`, `route`, and `status_code`.",
        "2. Compare current 15m window against same hour yesterday.",
        "3. Check recent commits touching the affected route.",
      ].join("\n"),
    },
    {
      id: "tpl-2",
      name: "PostgreSQL Lock & Bloat Check",
      slug: "postgres-lock-bloat-check",
      category: "Database",
      description: "Identifies blocking transactions, idle-in-transaction sessions, and PgBouncer saturation.",
      tags: ["postgres", "database", "locks"],
      instructions: [
        "# PostgreSQL Lock & Bloat Check",
        "",
        "1. Inspect `pg_stat_activity` wait events and lock tree.",
        "2. Check PgBouncer active vs waiting client connections.",
        "3. Correlate long-running queries with recent migrations.",
      ].join("\n"),
    },
    {
      id: "tpl-3",
      name: "Kubernetes CrashLoop Diagnosis",
      slug: "k8s-crashloop-diagnosis",
      category: "Infrastructure",
      description: "Collects previous container logs, OOMKill exit codes, and readiness probe failures.",
      tags: ["kubernetes", "oom", "pods"],
      instructions: [
        "# Kubernetes CrashLoop Diagnosis",
        "",
        "1. Check container termination reason (`OOMKilled` vs `Error`).",
        "2. Compare memory limits against working-set peak.",
        "3. Inspect liveness/readiness probe timeouts.",
      ].join("\n"),
    },
  ];

  const heatmapCounts: Record<string, number[]> = {
    "sk-1": [4, 7, 5, 9, 6, 1, 2],
    "sk-2": [3, 4, 8, 6, 5, 1, 1],
    "sk-3": [2, 3, 2, 4, 5, 2, 1],
  };

  const heatmap: SkillHeatmapCell[] = skillsList.flatMap((skill) =>
    heatmapDays.map((day, idx) => ({
      skill_id: skill.id,
      skill_name: skill.name,
      day,
      count: heatmapCounts[skill.id]?.[idx] ?? 0,
      success_rate: skill.success_rate,
    })),
  );

  const sourceMeta: Record<string, Omit<KnowledgeSourceDetail, "id" | "name" | "enabled">> = {
    "src-1": {
      provider: "confluence",
      available_folders: ["SRE/", "Runbooks/", "Postmortems/", "Architecture/"],
      folder_filters: ["SRE/", "Runbooks/", "Postmortems/"],
      last_synced_at: ago(14),
      sync_status: "synced",
      docs_indexed: 142,
      sync_error: null,
    },
    "src-2": {
      provider: "notion",
      available_folders: ["Engineering Wiki/", "Incident Reviews/", "Vendor SLAs/", "Onboarding/"],
      folder_filters: ["Engineering Wiki/", "Incident Reviews/"],
      last_synced_at: ago(60 * 5),
      sync_status: "error",
      docs_indexed: 38,
      sync_error: {
        code: "NOTION_403_FORBIDDEN",
        message: "Integration token lacks read access to database 'Vendor SLAs' (HTTP 403).",
        failed_path: "Vendor SLAs/northwind-traders",
        occurred_at: ago(60 * 5),
      },
    },
  };

  const extraSources: KnowledgeSourceDetail[] = [
    {
      id: "src-3",
      name: "GitHub",
      enabled: true,
      provider: "github",
      available_folders: ["kb/services/", "kb/runbooks/", "docs/architecture/", "deploy/"],
      folder_filters: ["kb/services/", "kb/runbooks/", "docs/architecture/"],
      last_synced_at: ago(6),
      sync_status: "synced",
      docs_indexed: 64,
      sync_error: null,
    },
  ];

  return {
    fileDetails,
    proposalDiffs,
    alertRules,
    guidance,
    dashboards,
    wiki,
    skills: {
      skills: skillsList,
      templates: skillTemplates,
      heatmap_days: heatmapDays,
      heatmap,
    },
    sourceMeta,
    extraSources,
  };
}

function getExtra(): ExtraKnowledgeState {
  let state = extraByDb.get(db);
  if (!state) {
    state = buildExtraState();
    extraByDb.set(db, state);
  }
  return state;
}

function toFileDetail(file: MockDb["files"][number]): KnowledgeFileDetail {
  const extra = getExtra();
  const detail = extra.fileDetails[file.id] ?? {
    content: `# ${file.title}\n\nNo content yet.\n`,
    linked_alert_rules: [],
  };
  return {
    ...file,
    content: detail.content,
    linked_alert_rules: detail.linked_alert_rules,
  };
}

function toProposalWithDiff(proposal: MockDb["proposals"][number]): MemoryProposalWithDiff {
  const extra = getExtra();
  const diff: ProposalDiff = extra.proposalDiffs[proposal.id] ?? {
    target_path: "Cinipal.md",
    additions: 1,
    deletions: 0,
    lines: [
      { type: "context", old_line: 1, new_line: 1, text: "## Learned Guidance" },
      { type: "add", old_line: null, new_line: 2, text: `- ${proposal.text}` },
    ],
  };
  return { ...proposal, diff };
}

function listAllSources(): KnowledgeSourceDetail[] {
  const extra = getExtra();
  const baseSources: KnowledgeSourceDetail[] = db.sources.map((src) => {
    const meta = extra.sourceMeta[src.id] ?? {
      provider: src.name.toLowerCase().includes("notion")
        ? "notion"
        : src.name.toLowerCase().includes("github")
          ? "github"
          : "confluence",
      available_folders: ["General/"],
      folder_filters: ["General/"],
      last_synced_at: null,
      sync_status: "never" as const,
      docs_indexed: 0,
      sync_error: null,
    };
    return { ...src, ...meta };
  });
  return [...baseSources, ...extra.extraSources];
}

function findSource(id: string): { detail: KnowledgeSourceDetail; isBase: boolean } {
  const extra = getExtra();
  const base = db.sources.find((s) => s.id === id);
  if (base) {
    const detail = listAllSources().find((s) => s.id === id)!;
    return { detail, isBase: true };
  }
  const ext = extra.extraSources.find((s) => s.id === id);
  if (ext) return { detail: ext, isBase: false };
  throw notFound("source");
}

function slugify(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "") || "custom-skill";
}

function buildGeneratedDashboardSummary(name: string, provider: "grafana" | "datadog", service: string): {
  summary: string;
  key_panels: string[];
} {
  const vendor = provider === "grafana" ? "Grafana" : "Datadog";
  return {
    summary: `Auto-generated ${vendor} guidance for "${name}" (${service}): inspect error rate, saturation, and latency p99 panels first, then correlate spikes against recent deployments and dependency health.`,
    key_panels: ["Request Error Rate", "Latency p99", `${service} Saturation`, "Deploy Annotations"],
  };
}

function toMemoryRow(proposal: MockDb["proposals"][number]) {
  const approved = proposal.status === "approved";
  return {
    id: proposal.id,
    title: proposal.text.slice(0, 48),
    text: proposal.text,
    path: `memories/${proposal.id}.md`,
    status: proposal.status,
    state: proposal.status === "approved" ? "published" : proposal.status === "rejected" ? "rejected" : "proposed",
    investigation_id: proposal.investigation_id,
    related_investigation: approved
      ? { id: proposal.investigation_id, href: `/investigations/${proposal.investigation_id}` }
      : null,
    decided_by: proposal.reviewed_by?.id ?? null,
    created_at: proposal.created_at,
    published_at: approved ? proposal.created_at : null,
  };
}

export const handlers = [
  route("get", `${BASE}/pages`, { permission: "knowledge.read" }, () =>
    all(
      db.files.map((file) => ({
        id: file.id,
        path: file.path,
        kind: file.kind,
        title: file.title,
        summary: file.title,
        updated_at: file.updated_at,
        source: "kb",
      })),
    ),
  ),
  http.get(/\/api\/v1\/knowledge\/pages\/.+/, ({ request }) => {
    const id = decodeURIComponent(new URL(request.url).pathname.replace("/api/v1/knowledge/pages/", ""));
    const file = db.files.find((row) => row.id === id || row.path === id);
    if (!file) return HttpResponse.json({ error: { code: "not_found", message: "This wiki page does not exist." } }, { status: 404 });
    const detail = toFileDetail(file);
    return HttpResponse.json({
      id: file.id,
      path: file.path,
      kind: file.kind,
      title: file.title,
      summary: file.title,
      updated_at: file.updated_at,
      content: detail.content,
      read_only: true,
    });
  }),
  route("get", `${BASE}/memories`, { permission: "knowledge.read" }, () => all(db.proposals.map(toMemoryRow))),
  route("post", `${BASE}/memories/:id/approve`, { permission: "knowledge.write" }, ({ me, params }) => {
    const row = find(db.proposals, params.id, "memory");
    Object.assign(row, { status: "approved", reviewed_by: person(me) });
    return toMemoryRow(row);
  }),
  route("post", `${BASE}/memories/:id/reject`, { permission: "knowledge.write" }, ({ me, params }) => {
    const row = find(db.proposals, params.id, "memory");
    Object.assign(row, { status: "rejected", reviewed_by: person(me) });
    return toMemoryRow(row);
  }),
  http.get("/api/v1/knowledge/memories/:id/download", ({ params }) => {
    const row = db.proposals.find((proposal) => proposal.id === params.id);
    if (!row) return HttpResponse.json({ error: { code: "not_found", message: "This memory does not exist." } }, { status: 404 });
    return new HttpResponse(row.text, {
      headers: {
        "Content-Type": "text/markdown; charset=utf-8",
        "Content-Disposition": `attachment; filename="${row.id}.md"`,
      },
    });
  }),
  route("get", `${BASE}/uploads`, { permission: "knowledge.read" }, () => all([])),

  // Files & Document Editor
  route("get", `${BASE}/files`, { permission: "knowledge.read" }, () => all(db.files.map(toFileDetail))),
  route("get", `${BASE}/alert-rules`, { permission: "knowledge.read" }, () => all(getExtra().alertRules)),
  route("post", `${BASE}/files`, { permission: "knowledge.write", status: 201 }, async ({ me, body }) => {
    const input = await body<CreateKnowledgeFileInput>();
    const title = input.title?.trim();
    const rawPath = input.path?.trim();
    if (!title || !rawPath) throw invalid("Title and path are required.");
    const existingPaths = new Set(db.files.map((f) => f.path));
    let path = rawPath;
    if (existingPaths.has(path)) {
      const dotIdx = rawPath.lastIndexOf(".");
      const stem = dotIdx > 0 ? rawPath.slice(0, dotIdx) : rawPath;
      const ext = dotIdx > 0 ? rawPath.slice(dotIdx) : "";
      let suffix = 2;
      while (existingPaths.has(`${stem}-${suffix}${ext}`)) suffix += 1;
      path = `${stem}-${suffix}${ext}`;
    }
    const kind = input.kind ?? "runbook";
    const id = nextId("kf");
    const row = {
      id,
      path,
      kind,
      title,
      updated_at: new Date().toISOString(),
      updated_by: me.email,
    };
    db.files.unshift(row);
    getExtra().fileDetails[id] = {
      content: input.content ?? `# ${title}\n`,
      linked_alert_rules: input.linked_alert_rules ?? [],
    };
    return toFileDetail(row);
  }),
  route("put", `${BASE}/files/:id`, { permission: "knowledge.write" }, async ({ me, params, body }) => {
    const row = find(db.files, params.id, "file");
    const input = await body<UpdateKnowledgeFileInput>();
    if (input.title !== undefined) {
      const nextTitle = input.title.trim();
      if (!nextTitle) throw invalid("Title cannot be empty.");
      row.title = nextTitle;
    }
    if (input.path !== undefined) {
      const nextPath = input.path.trim();
      if (!nextPath) throw invalid("Path cannot be empty.");
      row.path = nextPath;
    }
    if (input.kind !== undefined) row.kind = input.kind;
    row.updated_at = new Date().toISOString();
    row.updated_by = me.email;

    const extra = getExtra();
    const prev = extra.fileDetails[row.id] ?? { content: "", linked_alert_rules: [] };
    extra.fileDetails[row.id] = {
      content: input.content !== undefined ? input.content : prev.content,
      linked_alert_rules: input.linked_alert_rules !== undefined ? input.linked_alert_rules : prev.linked_alert_rules,
    };
    return toFileDetail(row);
  }),

  // Proposals with diffs
  route("get", `${BASE}/proposals`, { permission: "knowledge.read" }, () => all(db.proposals.map(toProposalWithDiff))),
  route("post", `${BASE}/proposals/:id/:decision`, { permission: "knowledge.write" }, ({ me, params }) => {
    if (params.decision !== "approve" && params.decision !== "reject") throw notFound("page");
    const row = find(db.proposals, params.id, "proposal");
    Object.assign(row, {
      status: params.decision === "approve" ? "approved" : "rejected",
      reviewed_by: person(me),
    });
    return toProposalWithDiff(row);
  }),

  // Guidance Document (Cinipal.md) & AI suggestions
  route("get", `${BASE}/guidance`, { permission: "knowledge.read" }, () => getExtra().guidance),
  route("put", `${BASE}/guidance`, { permission: "knowledge.write" }, async ({ me, body }) => {
    const { content } = await body<{ content: string }>();
    const guidance = getExtra().guidance;
    guidance.content = content;
    guidance.updated_at = new Date().toISOString();
    guidance.updated_by = me.email;
    return guidance;
  }),
  route(
    "post",
    `${BASE}/guidance/suggestions/:id/:decision`,
    { permission: "knowledge.write" },
    ({ me, params }) => {
      if (params.decision !== "accept" && params.decision !== "reject") throw notFound("suggestion");
      const guidance = getExtra().guidance;
      const sug = find(guidance.suggestions, params.id, "suggestion");
      sug.status = params.decision === "accept" ? "accepted" : "rejected";
      if (params.decision === "accept") {
        if (guidance.content.includes(sug.before_snippet)) {
          guidance.content = guidance.content.replace(sug.before_snippet, sug.after_snippet);
        } else {
          const addedLines: DiffLine[] = sug.diff.lines.filter((l) => l.type === "add");
          guidance.content = `${guidance.content.trimEnd()}\n${addedLines.map((l) => l.text).join("\n")}\n`;
        }
        guidance.updated_at = new Date().toISOString();
        guidance.updated_by = me.email;
      }
      return guidance;
    },
  ),

  // Dashboard Guidance
  route("get", `${BASE}/dashboards`, { permission: "knowledge.read" }, () => all(getExtra().dashboards)),
  route("post", `${BASE}/dashboards`, { permission: "knowledge.write", status: 201 }, async ({ me, body }) => {
    const input = await body<{
      name: string;
      provider: "grafana" | "datadog";
      url: string;
      service: string;
    }>();
    if (!input.name?.trim() || !input.url?.trim()) throw invalid("Dashboard name and URL are required.");
    const service = input.service?.trim() || "orders-sync";
    const generated = buildGeneratedDashboardSummary(input.name.trim(), input.provider, service);
    const created: DashboardGuidanceItem = {
      id: nextId("dash"),
      name: input.name.trim(),
      provider: input.provider,
      url: input.url.trim(),
      service,
      summary: generated.summary,
      key_panels: generated.key_panels,
      updated_at: new Date().toISOString(),
      updated_by: me.email,
    };
    getExtra().dashboards.unshift(created);
    return created;
  }),
  route("put", `${BASE}/dashboards/:id`, { permission: "knowledge.write" }, async ({ me, params, body }) => {
    const item = find(getExtra().dashboards, params.id, "dashboard");
    const input = await body<{ summary: string; key_panels?: string[] }>();
    item.summary = input.summary;
    if (input.key_panels) item.key_panels = input.key_panels;
    item.updated_at = new Date().toISOString();
    item.updated_by = me.email;
    return item;
  }),

  // Production World Model / Wiki
  route("get", `${BASE}/world`, { permission: "knowledge.read" }, () => getExtra().wiki),
  route("post", `${BASE}/world/regenerate`, { permission: "knowledge.write" }, () => {
    const wiki = getExtra().wiki;
    wiki.regeneration = {
      last_run_at: new Date().toISOString(),
      duration_seconds: 34,
      pages_added: 0,
      pages_updated: wiki.pages.length,
      pages_removed: 0,
      status: "up_to_date",
    };
    return wiki;
  }),
  route("post", `${BASE}/world/:id/comments`, { permission: "knowledge.write", status: 201 }, async ({ me, params, body }) => {
    const page = find(getExtra().wiki.pages, params.id, "wiki page");
    const input = await body<{ body: string; quote?: string | null }>();
    const text = input.body?.trim();
    if (!text) throw invalid("Comment body cannot be empty.");
    const comment: WikiComment = {
      id: nextId("wcom"),
      author: me.email,
      quote: input.quote?.trim() || null,
      body: text,
      created_at: new Date().toISOString(),
    };
    page.comments.push(comment);
    return comment;
  }),

  // Skills
  route("get", `${BASE}/skills`, { permission: "knowledge.read" }, () => getExtra().skills),
  route("post", `${BASE}/skills`, { permission: "knowledge.write", status: 201 }, async ({ me, body }) => {
    const input = await body<{
      name: string;
      description: string;
      tags: string[];
      instructions: string;
      source?: "custom" | "template";
    }>();
    if (!input.name?.trim()) throw invalid("Skill name is required.");
    const payload = getExtra().skills;
    const item: SkillItem = {
      id: nextId("sk"),
      name: input.name.trim(),
      slug: slugify(input.name),
      description: input.description?.trim() || "Custom investigation skill.",
      source: input.source ?? "custom",
      source_url: null,
      tags: input.tags ?? [],
      instructions: input.instructions ?? `# ${input.name.trim()}\n`,
      invocations_30d: 0,
      success_rate: 100,
      updated_at: new Date().toISOString(),
      updated_by: me.email,
    };
    payload.skills.unshift(item);
    for (const day of payload.heatmap_days) {
      payload.heatmap.push({
        skill_id: item.id,
        skill_name: item.name,
        day,
        count: 0,
        success_rate: 100,
      });
    }
    return item;
  }),
  route("put", `${BASE}/skills/:id`, { permission: "knowledge.write" }, async ({ me, params, body }) => {
    const payload = getExtra().skills;
    const item = find(payload.skills, params.id, "skill");
    const input = await body<{ name: string; description: string; tags: string[]; instructions: string }>();
    if (!input.name?.trim()) throw invalid("Skill name is required.");
    item.name = input.name.trim();
    item.slug = slugify(input.name);
    item.description = input.description.trim();
    item.tags = input.tags;
    item.instructions = input.instructions;
    item.updated_at = new Date().toISOString();
    item.updated_by = me.email;
    for (const cell of payload.heatmap) {
      if (cell.skill_id === item.id) cell.skill_name = item.name;
    }
    return item;
  }),
  route("post", `${BASE}/skills/import`, { permission: "knowledge.write", status: 201 }, async ({ me, body }) => {
    const { url } = await body<{ url: string }>();
    const trimmed = url?.trim() ?? "";
    if (!/^https:\/\/github\.com\/[^/]+\/[^/]+/.test(trimmed)) {
      throw invalid("Enter a valid GitHub URL (https://github.com/owner/repo/...).");
    }
    const rawFile = trimmed.split("/").pop()?.replace(/\.md$/i, "") || "imported-skill";
    const name = rawFile
      .split(/[-_]+/)
      .filter(Boolean)
      .map((part) => part[0]!.toUpperCase() + part.slice(1))
      .join(" ");
    const payload = getExtra().skills;
    const item: SkillItem = {
      id: nextId("sk"),
      name,
      slug: slugify(name),
      description: `Imported from ${trimmed}`,
      source: "github",
      source_url: trimmed,
      tags: ["github", "imported"],
      instructions: `# ${name}\n\nImported from \`${trimmed}\`.\n\n1. Inspect telemetry for the target service.\n2. Correlate recent changes and propose a safe fix.\n`,
      invocations_30d: 1,
      success_rate: 100,
      updated_at: new Date().toISOString(),
      updated_by: me.email,
    };
    payload.skills.unshift(item);
    for (const day of payload.heatmap_days) {
      payload.heatmap.push({
        skill_id: item.id,
        skill_name: item.name,
        day,
        count: day === "Fri" ? 1 : 0,
        success_rate: 100,
      });
    }
    return item;
  }),

  // Sources (GitHub, Confluence, Notion + folder filters + manual sync + error details)
  route("get", `${BASE}/sources`, { permission: "knowledge.read" }, () => all(listAllSources())),
  route("put", `${BASE}/sources/:id`, { permission: "connections.manage" }, async ({ params, body }) => {
    const input = await body<{ enabled?: boolean; folder_filters?: string[] }>();
    const { detail, isBase } = findSource(params.id!);
    if (isBase) {
      const base = find(db.sources, params.id, "source");
      if (input.enabled !== undefined) base.enabled = input.enabled;
      const meta = getExtra().sourceMeta[base.id];
      if (meta && input.folder_filters !== undefined) {
        meta.folder_filters = input.folder_filters;
      }
      return listAllSources().find((s) => s.id === base.id)!;
    }
    if (input.enabled !== undefined) detail.enabled = input.enabled;
    if (input.folder_filters !== undefined) detail.folder_filters = input.folder_filters;
    return detail;
  }),
  route("post", `${BASE}/sources/:id/sync`, { permission: "connections.manage" }, ({ params }) => {
    const { detail, isBase } = findSource(params.id!);
    const nowIso = new Date().toISOString();
    if (isBase) {
      const meta = getExtra().sourceMeta[detail.id];
      if (meta) {
        meta.last_synced_at = nowIso;
        if (detail.id === "src-2" && meta.folder_filters.includes("Vendor SLAs/")) {
          meta.sync_status = "error";
          meta.sync_error = {
            code: "NOTION_403_FORBIDDEN",
            message: "Integration token lacks read access to database 'Vendor SLAs' (HTTP 403).",
            failed_path: "Vendor SLAs/northwind-traders",
            occurred_at: nowIso,
          };
        } else {
          meta.sync_status = "synced";
          meta.sync_error = null;
          meta.docs_indexed = Math.max(meta.docs_indexed, 42);
        }
      }
      return listAllSources().find((s) => s.id === detail.id)!;
    }
    detail.last_synced_at = nowIso;
    detail.sync_status = "synced";
    detail.sync_error = null;
    detail.docs_indexed += 2;
    return detail;
  }),
];
