import type {
  AutoDeployRule,
  AutoDeployRuleInput,
  BulkDeployItem,
  CreateScheduleInput,
  CreateWorkerInput,
  ScanCandidate,
  UpdateWorkerInput,
  WorkerDetail,
  WorkerPlatform,
} from "../../pages/workers/api";
import { db } from "../db";
import { find, invalid, route } from "../http";

interface WorkersStore {
  workers: WorkerDetail[];
  autoDeployRules: AutoDeployRule[];
  scanCandidates: ScanCandidate[];
  seq: number;
}

const stores = new WeakMap<object, WorkersStore>();

function ago(minutes: number): string {
  return new Date(Date.now() - minutes * 60_000).toISOString();
}

function ahead(minutes: number): string {
  return new Date(Date.now() + minutes * 60_000).toISOString();
}

function seedWorkersStore(): WorkersStore {
  const workers: WorkerDetail[] = [
    {
      id: "wrk-orders-prod",
      name: "Orders & Pricing Guard",
      platform: "slack",
      channelName: "#inc-orders-prod",
      description:
        "Monitors orders-sync price cache freshness, queue backlog, and upstream catalog sync latencies in production.",
      status: "urgent",
      pinned: true,
      services: ["orders-sync", "price-cache", "catalog-api"],
      recentInvestigations: [
        {
          id: "inv-1007",
          title: "StalePrices alert firing on orders-sync (>14m lag)",
          status: "running",
          startedAt: ago(9),
          summary: "Correlated Redis eviction spike with catalog-api v2.18.4 rollout; verifying cache warm-up.",
        },
        {
          id: "inv-1006",
          title: "OrderQueueBacklog depth climbed above 1,200 msgs",
          status: "completed",
          startedAt: ago(195),
          summary: "Worker concurrency cap reached during flash sale; scaled consumer group to 12 pods.",
        },
      ],
      participants: [
        { id: "u-1", name: "Igor Djuric", initials: "ID", role: "Primary On-call" },
        { id: "u-2", name: "Elena Novak", initials: "EN", role: "Orders Tech Lead" },
        { id: "u-3", name: "Marcus Chen", initials: "MC", role: "Infra SRE" },
      ],
      usage: {
        runsUsed: 168,
        runsLimit: 200,
        tokensUsedK: 842,
        tokensLimitK: 1000,
        periodLabel: "Dec 1 – Dec 31",
      },
      impact: {
        mttrMinutes: 11.4,
        mttrDeltaPct: -42,
        alertsHandled: 64,
        autoResolvedPct: 78,
        hoursSaved: 26.5,
        activeIncidents: 1,
      },
      timeline: [
        {
          id: "tl-1",
          timestamp: ago(12),
          kind: "alert",
          title: "StalePrices firing (critical)",
          detail: "orders_sync_price_age_seconds crossed 840s threshold on prod-eu-west-1.",
          actor: "Grafana Alerting",
        },
        {
          id: "tl-2",
          timestamp: ago(11),
          kind: "investigation",
          title: "Autonomous investigation started",
          detail: "Opened run inv-1007 and pulled last 30m of Loki error signatures and Prometheus cache metrics.",
          actor: "Orders & Pricing Guard",
          investigationId: "inv-1007",
        },
        {
          id: "tl-3",
          timestamp: ago(7),
          kind: "hypothesis",
          title: "Root cause narrowed to Redis maxmemory evictions",
          detail: "92% confidence: catalog-api v2.18.4 enlarged SKU payload by 3.1x, triggering volatile-lru eviction.",
          actor: "Orders & Pricing Guard",
        },
        {
          id: "tl-4",
          timestamp: ago(4),
          kind: "action",
          title: "Proposed cache_flush + payload slimming flag",
          detail: "Posted Approve / Deny buttons in #inc-orders-prod; awaiting on-call sign-off.",
          actor: "Orders & Pricing Guard",
        },
      ],
      alerts: [
        {
          id: "al-101",
          name: "StalePrices",
          severity: "critical",
          state: "firing",
          triggeredAt: ago(12),
          service: "orders-sync",
          summary: "Price cache age 842s (SLO < 300s) across 3 replicas.",
        },
        {
          id: "al-102",
          name: "RedisEvictionsHigh",
          severity: "warning",
          state: "acknowledged",
          triggeredAt: ago(14),
          service: "price-cache",
          summary: "Eviction rate 410 keys/s sustained for 10m.",
        },
        {
          id: "al-103",
          name: "OrderQueueBacklog",
          severity: "warning",
          state: "resolved",
          triggeredAt: ago(198),
          service: "orders-sync",
          summary: "Queue depth peaked at 1,248 and drained after consumer scale-up.",
        },
      ],
      scratchpad: {
        updatedAt: ago(2),
        statusSummary:
          "Active triage on StalePrices: Redis cache evictions spiked 14m after catalog-api v2.18.4 deploy. Safe fix proposal is ready for approval.",
        hypotheses: [
          {
            id: "hyp-1",
            title: "catalog-api v2.18.4 payload bloat caused Redis LRU thrashing",
            confidence: 92,
            status: "confirmed",
            notes:
              "Average serialized SKU entry jumped from 4.2 KB to 13.1 KB at 17:34 UTC. Cache hit ratio fell from 98.4% to 61.2% within 6 minutes.",
            citations: [
              {
                id: "cit-1",
                label: "[1] Prometheus · redis_evicted_keys_total",
                title: "Redis eviction spike on price-cache-01",
                source: "Prometheus (prod-eu-west-1)",
                snippet: "rate(redis_evicted_keys_total{cluster='price-cache'}[5m]) = 412.6/s (baseline: 0.4/s)",
              },
              {
                id: "cit-2",
                label: "[2] Loki · orders-sync error logs",
                title: "Repeated cache miss fallback timeouts",
                source: "Loki · {service='orders-sync'}",
                snippet: "level=warn msg='price cache miss; fallback to catalog-api timed out after 1500ms' sku=SKU-88412",
              },
            ],
          },
          {
            id: "hyp-2",
            title: "Upstream database lock contention on pricing_rules table",
            confidence: 14,
            status: "ruled_out",
            notes: "Postgres p99 query time remains flat at 8.4ms with zero waiting locks in pg_stat_activity.",
            citations: [
              {
                id: "cit-3",
                label: "[3] Postgres · pg_stat_activity",
                title: "No lock waits on pricing_rules",
                source: "Prometheus · postgres_exporter",
                snippet: "pg_locks_waiting{db='orders'} = 0; p99_query_ms = 8.4ms",
              },
            ],
          },
        ],
        sparklines: [
          {
            label: "Price Cache Age",
            unit: "s",
            current: "842s",
            baseline: "48s",
            status: "critical",
            points: [42, 46, 51, 49, 64, 140, 310, 520, 690, 780, 842],
          },
          {
            label: "Redis Hit Ratio",
            unit: "%",
            current: "61.2%",
            baseline: "98.4%",
            status: "critical",
            points: [98.6, 98.4, 98.3, 97.9, 91.2, 82.4, 74.0, 68.5, 64.1, 62.0, 61.2],
          },
          {
            label: "Orders Sync p99",
            unit: "ms",
            current: "1,480ms",
            baseline: "190ms",
            status: "warn",
            points: [185, 192, 198, 210, 340, 620, 910, 1180, 1320, 1410, 1480],
          },
        ],
        notes:
          "Next step: once on-call approves disabling verbose_sku_metadata flag, verify price_age drops below 120s over a 5-minute window and draft runbook update.",
      },
      channelFeed: [
        {
          id: "cf-1",
          author: "Grafana Alerting",
          initials: "GA",
          isBot: true,
          timestamp: ago(12),
          text: "[FIRING:1] StalePrices (orders-sync · prod-eu-west-1) — price age 842s exceeds 300s threshold.",
          reactions: ["eyes 3"],
        },
        {
          id: "cf-2",
          author: "Orders & Pricing Guard",
          initials: "CP",
          isBot: true,
          timestamp: ago(9),
          text: "Investigating StalePrices (run inv-1007). Found 412 keys/s Redis evictions starting 6m after catalog-api v2.18.4 deploy. Preparing safe flag rollback proposal.",
          threadReplies: 4,
          reactions: ["white_check_mark 2", "zap 1"],
        },
        {
          id: "cf-3",
          author: "Elena Novak",
          initials: "EN",
          timestamp: ago(5),
          text: "@Cinipal can you confirm Postgres isn't slowing down the fallback reads?",
          reactions: ["thumbsup 1"],
        },
        {
          id: "cf-4",
          author: "Orders & Pricing Guard",
          initials: "CP",
          isBot: true,
          timestamp: ago(4),
          text: "Confirmed: Postgres p99 is 8.4ms with 0 lock waits. Bottleneck is 100% Redis LRU eviction from the larger v2.18.4 SKU payload.",
        },
      ],
      privateChat: [
        {
          id: "pc-1",
          role: "user",
          text: "Summarize the safest remediation without flushing the entire Redis cluster.",
          timestamp: ago(6),
        },
        {
          id: "pc-2",
          role: "worker",
          text: "Toggle `verbose_sku_metadata=false` on `catalog-api` first so new writes drop back to 4.2 KB, then let the 10-minute TTL cycle naturally reclaim 68% of memory with zero cold-start thundering herd.",
          timestamp: ago(5),
          citations: [
            { id: "cit-1", label: "[1] Prometheus · redis_evicted_keys_total" },
            { id: "cit-2", label: "[2] Loki · orders-sync error logs" },
          ],
        },
      ],
      schedules: [
        {
          id: "sch-1",
          name: "Price Cache Freshness SLO Sweep",
          cron: "*/15 * * * *",
          cadenceLabel: "Every 15 min",
          enabled: true,
          lastRunAt: ago(11),
          nextRunAt: ahead(4),
          prompt: "Check orders_sync_price_age_seconds and Redis eviction rate across all regions.",
        },
        {
          id: "sch-2",
          name: "Daily Flash-Sale Capacity Check",
          cron: "0 8 * * *",
          cadenceLabel: "Daily at 08:00 UTC",
          enabled: true,
          lastRunAt: ago(560),
          nextRunAt: ahead(880),
          prompt: "Verify orders-sync consumer lag headroom and Redis memory utilization stays below 70%.",
        },
      ],
      updatedAt: ago(2),
    },
    {
      id: "wrk-payments-teams",
      name: "Payments Webhook Sentinel",
      platform: "teams",
      channelName: "Teams · Payments SRE",
      description:
        "Triages payment-webhook 5xx spikes, Stripe signature mismatches, and idempotency retry loops for the Payments squad.",
      status: "attention",
      pinned: true,
      services: ["payment-webhook", "ledger-writer", "stripe-relay"],
      recentInvestigations: [
        {
          id: "inv-1005",
          title: "PaymentWebhookFailures intermittent 502s from stripe-relay",
          status: "escalated",
          startedAt: ago(46),
          summary: "Elevated TLS handshake resets on egress NAT gateway-2; routed traffic to gateway-1.",
        },
        {
          id: "inv-1002",
          title: "Idempotency key collision warning on EU retries",
          status: "completed",
          startedAt: ago(420),
          summary: "Benign duplicate webhook delivery from Stripe retry window; zero double charges.",
        },
      ],
      participants: [
        { id: "u-4", name: "Priya Patel", initials: "PP", role: "Payments On-call" },
        { id: "u-5", name: "Liam O'Connor", initials: "LO", role: "Staff Engineer" },
      ],
      usage: {
        runsUsed: 94,
        runsLimit: 150,
        tokensUsedK: 410,
        tokensLimitK: 750,
        periodLabel: "Dec 1 – Dec 31",
      },
      impact: {
        mttrMinutes: 14.2,
        mttrDeltaPct: -31,
        alertsHandled: 41,
        autoResolvedPct: 71,
        hoursSaved: 18.0,
        activeIncidents: 1,
      },
      timeline: [
        {
          id: "tl-201",
          timestamp: ago(48),
          kind: "alert",
          title: "PaymentWebhookFailures warning",
          detail: "5xx rate reached 2.8% over 5m on eu-central egress.",
          actor: "Grafana Alerting",
        },
        {
          id: "tl-202",
          timestamp: ago(45),
          kind: "investigation",
          title: "Correlated NAT gateway-2 packet drops",
          detail: "Loki logs show upstream TLS EOF strictly on pods pinned to AZ-b.",
          actor: "Payments Webhook Sentinel",
          investigationId: "inv-1005",
        },
        {
          id: "tl-203",
          timestamp: ago(38),
          kind: "action",
          title: "Flagged for human verification",
          detail: "Escalated to Payments SRE in Microsoft Teams with egress failover command.",
          actor: "Payments Webhook Sentinel",
        },
      ],
      alerts: [
        {
          id: "al-201",
          name: "PaymentWebhookFailures",
          severity: "warning",
          state: "acknowledged",
          triggeredAt: ago(48),
          service: "payment-webhook",
          summary: "502 Bad Gateway rate at 2.8% on AZ-b egress NAT.",
        },
        {
          id: "al-202",
          name: "LedgerWriteLatency",
          severity: "info",
          state: "resolved",
          triggeredAt: ago(310),
          service: "ledger-writer",
          summary: "Transient p95 bump during hourly settlement batch.",
        },
      ],
      scratchpad: {
        updatedAt: ago(18),
        statusSummary:
          "Monitoring payment-webhook after AZ-b NAT egress mitigation. Error rate down from 2.8% to 0.3%; watching for full recovery.",
        hypotheses: [
          {
            id: "hyp-201",
            title: "AZ-b NAT gateway conntrack exhaustion causing TLS EOF",
            confidence: 87,
            status: "confirmed",
            notes: "aws_nat_packets_drop_count spiked simultaneously with payment-webhook 502s exclusively in eu-central-1b.",
            citations: [
              {
                id: "cit-201",
                label: "[1] CloudWatch · NATGateway ErrorPortAllocation",
                title: "Port allocation errors on nat-0b9a2f",
                source: "Prometheus · cloudwatch_exporter",
                snippet: "aws_nat_error_port_allocation_sum{az='eu-central-1b'} = 184",
              },
            ],
          },
        ],
        sparklines: [
          {
            label: "Webhook 5xx Rate",
            unit: "%",
            current: "0.3%",
            baseline: "0.05%",
            status: "warn",
            points: [0.05, 0.06, 0.4, 1.8, 2.8, 2.5, 1.7, 0.9, 0.5, 0.35, 0.3],
          },
          {
            label: "NAT Port Errors",
            unit: "/m",
            current: "12/m",
            baseline: "0/m",
            status: "warn",
            points: [0, 0, 22, 95, 184, 160, 88, 42, 24, 16, 12],
          },
        ],
        notes: "Recommend adding secondary elastic IP to nat-0b9a2f before weekend peak traffic.",
      },
      channelFeed: [
        {
          id: "cf-201",
          author: "Payments Webhook Sentinel",
          initials: "CP",
          isBot: true,
          timestamp: ago(45),
          text: "Detected 2.8% 502s on payment-webhook limited to AZ-b. Correlated with NAT gateway port allocation exhaustion.",
          threadReplies: 3,
          reactions: ["eyes 2"],
        },
        {
          id: "cf-202",
          author: "Priya Patel",
          initials: "PP",
          timestamp: ago(32),
          text: "Drained AZ-b egress weight to 10%. Watching error rate drop now.",
          reactions: ["white_check_mark 2"],
        },
      ],
      privateChat: [
        {
          id: "pc-201",
          role: "worker",
          text: "Webhook 5xx rate has dropped to 0.3% since AZ-b weight was reduced. Want me to draft the permanent NAT EIP Terraform PR notes?",
          timestamp: ago(25),
        },
      ],
      schedules: [
        {
          id: "sch-201",
          name: "Webhook Delivery SLO Check",
          cron: "*/30 * * * *",
          cadenceLabel: "Every 30 min",
          enabled: true,
          lastRunAt: ago(19),
          nextRunAt: ahead(11),
          prompt: "Audit Stripe webhook delivery latency, 5xx ratio, and dead-letter queue count.",
        },
      ],
      updatedAt: ago(18),
    },
    {
      id: "wrk-checkout-web",
      name: "Checkout Edge Shared Worker",
      platform: "web",
      channelName: "Web · Checkout Edge Room",
      description:
        "Shared browser-based SRE worker for checkout-api, cart-service, and CDN edge rules without requiring a Slack/Teams channel.",
      status: "stable",
      pinned: false,
      services: ["checkout-api", "cart-service", "cdn-edge"],
      recentInvestigations: [
        {
          id: "inv-1003",
          title: "Checkout p95 latency regression check after CDN config push",
          status: "completed",
          startedAt: ago(360),
          summary: "Confirmed p95 stayed within 180ms budget; zero origin fallback regressions.",
        },
      ],
      participants: [
        { id: "u-1", name: "Igor Djuric", initials: "ID", role: "Platform Lead" },
        { id: "u-6", name: "Sora Takahashi", initials: "ST", role: "Frontend Perf" },
      ],
      usage: {
        runsUsed: 42,
        runsLimit: 120,
        tokensUsedK: 198,
        tokensLimitK: 600,
        periodLabel: "Dec 1 – Dec 31",
      },
      impact: {
        mttrMinutes: 8.7,
        mttrDeltaPct: -51,
        alertsHandled: 29,
        autoResolvedPct: 89,
        hoursSaved: 14.5,
        activeIncidents: 0,
      },
      timeline: [
        {
          id: "tl-301",
          timestamp: ago(140),
          kind: "resolved",
          title: "Scheduled synthetic checkout check passed",
          detail: "All 6 global POPs returned 200 OK under 165ms p95.",
          actor: "Checkout Edge Shared Worker",
        },
      ],
      alerts: [
        {
          id: "al-301",
          name: "CheckoutLatencyP95",
          severity: "info",
          state: "resolved",
          triggeredAt: ago(365),
          service: "checkout-api",
          summary: "Brief 240ms spike during cache purge; auto-recovered in 90s.",
        },
      ],
      scratchpad: {
        updatedAt: ago(140),
        statusSummary: "All checkout SLOs green. Error budget burn rate is 0.4x (healthy).",
        hypotheses: [
          {
            id: "hyp-301",
            title: "No active anomalies detected across checkout edge",
            confidence: 98,
            status: "confirmed",
            notes: "Conversion funnel and API error rates match 7-day rolling baseline.",
            citations: [
              {
                id: "cit-301",
                label: "[1] Prometheus · checkout_http_duration_seconds",
                title: "Checkout p95 steady at 142ms",
                source: "Prometheus · global-edge",
                snippet: "histogram_quantile(0.95, rate(checkout_http_duration_seconds_bucket[5m])) = 0.142",
              },
            ],
          },
        ],
        sparklines: [
          {
            label: "Checkout p95",
            unit: "ms",
            current: "142ms",
            baseline: "155ms",
            status: "normal",
            points: [152, 149, 154, 148, 146, 145, 143, 144, 141, 143, 142],
          },
          {
            label: "Error Rate",
            unit: "%",
            current: "0.02%",
            baseline: "0.03%",
            status: "normal",
            points: [0.03, 0.03, 0.02, 0.02, 0.03, 0.02, 0.02, 0.02, 0.02, 0.02, 0.02],
          },
        ],
        notes: "Ready for Boxing Day traffic ramp; synthetic probes running every 10m.",
      },
      channelFeed: [
        {
          id: "cf-301",
          author: "Checkout Edge Shared Worker",
          initials: "CP",
          isBot: true,
          timestamp: ago(140),
          text: "Hourly checkout health summary: p95 142ms, 0.02% 5xx, cart-service CPU at 34%. All clear.",
          reactions: ["green_heart 2"],
        },
      ],
      privateChat: [
        {
          id: "pc-301",
          role: "worker",
          text: "Checkout edge is healthy. Ask me about POP latency, cart-service saturation, or recent CDN diffs.",
          timestamp: ago(140),
        },
      ],
      schedules: [
        {
          id: "sch-301",
          name: "Global POP Synthetic Audit",
          cron: "0 * * * *",
          cadenceLabel: "Hourly",
          enabled: true,
          lastRunAt: ago(40),
          nextRunAt: ahead(20),
          prompt: "Compare checkout p95 latency and 5xx rates across all 6 CDN POPs.",
        },
      ],
      updatedAt: ago(140),
    },
    {
      id: "wrk-platform-k8s",
      name: "K8s Cluster Catch-up Bot",
      platform: "slack",
      channelName: "#platform-k8s-ops",
      description:
        "Digests overnight pod restarts, HPA scaling events, and node pressure alerts so engineers can catch up in 2 minutes.",
      status: "catch_up",
      pinned: false,
      services: ["eks-prod-eu", "coredns", "ingress-nginx"],
      recentInvestigations: [
        {
          id: "inv-1001",
          title: "3 OOMKilled pods in analytics-worker overnight",
          status: "completed",
          startedAt: ago(510),
          summary: "Batch backfill job exceeded 2Gi limit; recommended raising memory limit to 4Gi.",
        },
      ],
      participants: [
        { id: "u-3", name: "Marcus Chen", initials: "MC", role: "Infra SRE" },
        { id: "u-7", name: "Ana Silva", initials: "AS", role: "Platform Eng" },
      ],
      usage: {
        runsUsed: 118,
        runsLimit: 120,
        tokensUsedK: 584,
        tokensLimitK: 600,
        periodLabel: "Dec 1 – Dec 31",
      },
      impact: {
        mttrMinutes: 16.0,
        mttrDeltaPct: -24,
        alertsHandled: 52,
        autoResolvedPct: 83,
        hoursSaved: 21.0,
        activeIncidents: 0,
      },
      timeline: [
        {
          id: "tl-401",
          timestamp: ago(510),
          kind: "alert",
          title: "KubePodOOMKilled (analytics-worker)",
          detail: "3 restarts overnight during hourly warehouse export.",
          actor: "Prometheus Alertmanager",
        },
        {
          id: "tl-402",
          timestamp: ago(498),
          kind: "resolved",
          title: "Auto-summarized for morning catch-up",
          detail: "No user-facing impact; PR recommendation posted to #platform-k8s-ops.",
          actor: "K8s Cluster Catch-up Bot",
        },
      ],
      alerts: [
        {
          id: "al-401",
          name: "KubePodOOMKilled",
          severity: "warning",
          state: "resolved",
          triggeredAt: ago(510),
          service: "eks-prod-eu",
          summary: "analytics-worker hit 2Gi memory limit 3 times overnight.",
        },
      ],
      scratchpad: {
        updatedAt: ago(290),
        statusSummary: "2 overnight findings ready for morning review; cluster is currently stable.",
        hypotheses: [
          {
            id: "hyp-401",
            title: "analytics-worker memory limit undersized for Q4 export volume",
            confidence: 95,
            status: "confirmed",
            notes: "Working set peaked at 2.18Gi during 03:00 UTC export.",
            citations: [
              {
                id: "cit-401",
                label: "[1] Prometheus · container_memory_working_set_bytes",
                title: "analytics-worker memory ceiling hit",
                source: "Prometheus · kube-state-metrics",
                snippet: "container_memory_working_set_bytes{pod=~'analytics-worker.*'} = 2.18Gi / 2.00Gi",
              },
            ],
          },
        ],
        sparklines: [
          {
            label: "Cluster Node CPU",
            unit: "%",
            current: "44%",
            baseline: "46%",
            status: "normal",
            points: [48, 46, 52, 55, 49, 45, 44, 43, 45, 44, 44],
          },
        ],
        notes: "Usage limit nearly reached (118/120 runs) — consider increasing monthly run cap.",
      },
      channelFeed: [
        {
          id: "cf-401",
          author: "K8s Cluster Catch-up Bot",
          initials: "CP",
          isBot: true,
          timestamp: ago(290),
          text: "Morning catch-up: 3 overnight OOMKills on analytics-worker (non-customer-facing). Suggest bumping memory limit 2Gi -> 4Gi.",
          reactions: ["eyes 4"],
        },
      ],
      privateChat: [
        {
          id: "pc-401",
          role: "worker",
          text: "I have 2 overnight cluster events summarized for your review. Ask me for the YAML diff for analytics-worker.",
          timestamp: ago(290),
        },
      ],
      schedules: [
        {
          id: "sch-401",
          name: "Morning Cluster Catch-up Digest",
          cron: "0 9 * * 1-5",
          cadenceLabel: "Weekdays 09:00 UTC",
          enabled: true,
          lastRunAt: ago(290),
          nextRunAt: ahead(1150),
          prompt: "Summarize overnight pod restarts, OOMKills, and node autoscaler events.",
        },
      ],
      updatedAt: ago(290),
    },
  ];

  const autoDeployRules: AutoDeployRule[] = [
    {
      id: "rule-1",
      name: "Production Incident Channels",
      platform: "slack",
      channelPattern: "#inc-*-prod",
      minAlertsPerWeek: 3,
      defaultRunsLimit: 200,
      enabled: true,
      matchedChannels: 4,
      updatedAt: ago(1440),
    },
    {
      id: "rule-2",
      name: "Microsoft Teams SRE Squads",
      platform: "teams",
      channelPattern: "Teams · * SRE",
      minAlertsPerWeek: 5,
      defaultRunsLimit: 150,
      enabled: true,
      matchedChannels: 2,
      updatedAt: ago(2880),
    },
    {
      id: "rule-3",
      name: "High-Noise Alert Channels",
      platform: "all",
      channelPattern: "*-alerts*",
      minAlertsPerWeek: 10,
      defaultRunsLimit: 120,
      enabled: false,
      matchedChannels: 3,
      updatedAt: ago(4320),
    },
  ];

  const scanCandidates: ScanCandidate[] = [
    {
      id: "scan-1",
      platform: "slack",
      channelName: "#alerts-search-prod",
      recommendedName: "Search Index Triage Worker",
      services: ["search-indexer", "opensearch-eu"],
      alertsPerWeek: 19,
      incidentsLast30d: 6,
      confidence: 96,
      reason: "High recurring shard rebalance & query timeout alerts with repeated manual Loki queries.",
      alreadyDeployed: false,
    },
    {
      id: "scan-2",
      platform: "teams",
      channelName: "Teams · Data Pipeline Ops",
      recommendedName: "Warehouse ETL Guard",
      services: ["airflow-prod", "dbt-runner", "snowflake-sync"],
      alertsPerWeek: 14,
      incidentsLast30d: 4,
      confidence: 91,
      reason: "Nightly DAG failure threads averaging 38m MTTR; strong fit for autonomous catch-up summaries.",
      alreadyDeployed: false,
    },
    {
      id: "scan-3",
      platform: "slack",
      channelName: "#auth-identity-alerts",
      recommendedName: "Auth & OIDC Watcher",
      services: ["auth-gateway", "oidc-broker"],
      alertsPerWeek: 8,
      incidentsLast30d: 3,
      confidence: 84,
      reason: "Token refresh latency spikes correlate cleanly with upstream IdP health checks.",
      alreadyDeployed: false,
    },
    {
      id: "scan-4",
      platform: "slack",
      channelName: "#inc-orders-prod",
      recommendedName: "Orders & Pricing Guard",
      services: ["orders-sync", "price-cache"],
      alertsPerWeek: 24,
      incidentsLast30d: 9,
      confidence: 99,
      reason: "Already protected by Orders & Pricing Guard.",
      alreadyDeployed: true,
    },
  ];

  return {
    workers,
    autoDeployRules,
    scanCandidates,
    seq: 10,
  };
}

function getStore(): WorkersStore {
  let store = stores.get(db.chats);
  if (!store) {
    store = seedWorkersStore();
    stores.set(db.chats, store);
  }
  return store;
}

function makeBlankWorker(
  id: string,
  input: {
    name: string;
    platform: WorkerPlatform;
    channelName: string;
    description: string;
    services: string[];
    runsLimit: number;
    initialSchedule?: string;
  },
): WorkerDetail {
  const now = new Date().toISOString();
  return {
    id,
    name: input.name,
    platform: input.platform,
    channelName: input.channelName,
    description: input.description || `Autonomous SRE worker monitoring ${input.channelName}.`,
    status: "stable",
    pinned: false,
    services: input.services.length > 0 ? input.services : ["core-api"],
    recentInvestigations: [],
    participants: [{ id: "u-1", name: "Igor Djuric", initials: "ID", role: "Owner" }],
    usage: {
      runsUsed: 0,
      runsLimit: input.runsLimit,
      tokensUsedK: 0,
      tokensLimitK: input.runsLimit * 5,
      periodLabel: "Dec 1 – Dec 31",
    },
    impact: {
      mttrMinutes: 0,
      mttrDeltaPct: 0,
      alertsHandled: 0,
      autoResolvedPct: 100,
      hoursSaved: 0,
      activeIncidents: 0,
    },
    timeline: [
      {
        id: `tl-${id}-init`,
        timestamp: now,
        kind: "action",
        title: "Worker deployed",
        detail: `Connected to ${input.channelName} and subscribed to alert streams.`,
        actor: "Cinipal Control",
      },
    ],
    alerts: [],
    scratchpad: {
      updatedAt: now,
      statusSummary: "Newly deployed — baseline telemetry is being collected.",
      hypotheses: [],
      sparklines: [
        {
          label: "Error Rate",
          unit: "%",
          current: "0.01%",
          baseline: "0.01%",
          status: "normal",
          points: [0.01, 0.01, 0.01, 0.01, 0.01, 0.01],
        },
      ],
      notes: "Add investigation context or runbook links here.",
    },
    channelFeed: [
      {
        id: `cf-${id}-init`,
        author: input.name,
        initials: "CP",
        isBot: true,
        timestamp: now,
        text: `Worker deployed and listening in ${input.channelName}. Mention @Cinipal or wait for alerts to trigger autonomous triage.`,
      },
    ],
    privateChat: [
      {
        id: `pc-${id}-init`,
        role: "worker",
        text: `Hi! I'm ${input.name}, connected to ${input.channelName}. Ask me to inspect metrics, recent deploys, or alert history anytime.`,
        timestamp: now,
      },
    ],
    schedules: input.initialSchedule
      ? [
          {
            id: `sch-${id}-1`,
            name: "Initial Health Sweep",
            cron: "0 * * * *",
            cadenceLabel: input.initialSchedule,
            enabled: true,
            lastRunAt: now,
            nextRunAt: ahead(60),
            prompt: `Check SLO health and error budgets for ${input.services.join(", ") || input.channelName}.`,
          },
        ]
      : [],
    updatedAt: now,
  };
}

export const handlers = [
  route("get", "/api/v1/workers", {}, () => {
    const store = getStore();
    return {
      items: store.workers,
      next_cursor: null,
      autoDeployRules: store.autoDeployRules,
      scanCandidates: store.scanCandidates,
    };
  }),

  route("get", "/api/v1/workers/:id", {}, ({ params }) => {
    const store = getStore();
    return find(store.workers, params.id, "worker");
  }),

  route("post", "/api/v1/workers", { status: 201 }, async ({ body }) => {
    const store = getStore();
    const input = await body<CreateWorkerInput>();
    if (!input.name?.trim()) throw invalid("Worker name is required.");
    if (!input.channelName?.trim()) throw invalid("Channel or workspace name is required.");
    const id = `wrk-${++store.seq}`;
    const worker = makeBlankWorker(id, {
      name: input.name.trim(),
      platform: input.platform ?? "slack",
      channelName: input.channelName.trim(),
      description: input.description?.trim() ?? "",
      services: input.services ?? [],
      runsLimit: Math.max(10, Number(input.runsLimit) || 150),
      initialSchedule: input.initialSchedule,
    });
    store.workers.unshift(worker);
    return worker;
  }),

  route("post", "/api/v1/workers/scan", {}, async ({ body }) => {
    const store = getStore();
    const payload = await body<{ platforms?: WorkerPlatform[] }>();
    const allowed = new Set(payload.platforms && payload.platforms.length > 0 ? payload.platforms : ["slack", "teams"]);
    const candidates = store.scanCandidates.filter((c) => allowed.has(c.platform));
    return {
      scannedAt: new Date().toISOString(),
      candidates,
    };
  }),

  route("post", "/api/v1/workers/bulk-deploy", { status: 201 }, async ({ body }) => {
    const store = getStore();
    const payload = await body<{ items: BulkDeployItem[] }>();
    if (!payload.items || payload.items.length === 0) {
      throw invalid("Select at least one recommended worker to deploy.");
    }
    const deployed: WorkerDetail[] = [];
    for (const item of payload.items) {
      const candidate = store.scanCandidates.find((c) => c.id === item.candidateId);
      if (!candidate || candidate.alreadyDeployed) continue;
      candidate.alreadyDeployed = true;
      const id = `wrk-${++store.seq}`;
      const created = makeBlankWorker(id, {
        name: item.name?.trim() || candidate.recommendedName,
        platform: candidate.platform,
        channelName: candidate.channelName,
        description: candidate.reason,
        services: candidate.services,
        runsLimit: Math.max(10, Number(item.runsLimit) || 150),
        initialSchedule: "Every 30 min",
      });
      store.workers.unshift(created);
      deployed.push(created);
    }
    return { deployed };
  }),

  route("put", "/api/v1/workers/:id", {}, async ({ params, body }) => {
    const store = getStore();
    const worker = find(store.workers, params.id, "worker");
    const patch = await body<UpdateWorkerInput>();
    if (patch.name !== undefined) {
      if (!patch.name.trim()) throw invalid("Worker name cannot be empty.");
      worker.name = patch.name.trim();
    }
    if (patch.description !== undefined) worker.description = patch.description.trim();
    if (patch.channelName !== undefined && patch.channelName.trim()) worker.channelName = patch.channelName.trim();
    if (patch.status !== undefined) worker.status = patch.status;
    if (patch.services !== undefined) worker.services = patch.services;
    if (patch.runsLimit !== undefined && patch.runsLimit >= 10) worker.usage.runsLimit = patch.runsLimit;
    if (patch.scratchpadNotes !== undefined) {
      worker.scratchpad.notes = patch.scratchpadNotes;
      worker.scratchpad.updatedAt = new Date().toISOString();
    }
    worker.updatedAt = new Date().toISOString();
    return worker;
  }),

  route("post", "/api/v1/workers/:id/pin", {}, ({ params }) => {
    const store = getStore();
    const worker = find(store.workers, params.id, "worker");
    worker.pinned = !worker.pinned;
    worker.updatedAt = new Date().toISOString();
    return worker;
  }),

  route("post", "/api/v1/workers/:id/delete", {}, ({ params }) => {
    const store = getStore();
    const index = store.workers.findIndex((w) => w.id === params.id);
    if (index === -1) find(store.workers, params.id, "worker");
    store.workers.splice(index, 1);
    return { deleted: true, id: params.id };
  }),

  route("post", "/api/v1/workers/:id/chat", {}, async ({ params, body }) => {
    const store = getStore();
    const worker = find(store.workers, params.id, "worker");
    const { text } = await body<{ text: string }>();
    if (!text?.trim()) throw invalid("Message cannot be empty.");
    const now = new Date().toISOString();
    worker.privateChat.push({
      id: `pc-${++store.seq}`,
      role: "user",
      text: text.trim(),
      timestamp: now,
    });
    const topCit = worker.scratchpad.hypotheses[0]?.citations[0];
    worker.privateChat.push({
      id: `pc-${++store.seq}`,
      role: "worker",
      text: `Checked ${worker.services.join(", ")} for "${text.trim()}". Current status is ${worker.status.replace("_", "-")}: ${worker.scratchpad.statusSummary}`,
      timestamp: new Date(Date.now() + 500).toISOString(),
      citations: topCit ? [{ id: topCit.id, label: topCit.label }] : undefined,
    });
    worker.updatedAt = now;
    return worker;
  }),

  route("post", "/api/v1/workers/:id/channel-message", {}, async ({ params, body, me }) => {
    const store = getStore();
    const worker = find(store.workers, params.id, "worker");
    const { text } = await body<{ text: string }>();
    if (!text?.trim()) throw invalid("Message cannot be empty.");
    const now = new Date().toISOString();
    worker.channelFeed.push({
      id: `cf-${++store.seq}`,
      author: me.email.split("@")[0] ?? "engineer",
      initials: (me.email.slice(0, 2) || "EN").toUpperCase(),
      timestamp: now,
      text: text.trim(),
    });
    worker.updatedAt = now;
    return worker;
  }),

  route("post", "/api/v1/workers/:id/schedules", {}, async ({ params, body }) => {
    const store = getStore();
    const worker = find(store.workers, params.id, "worker");
    const payload = await body<
      { action: "create"; schedule: CreateScheduleInput } | { action: "toggle"; scheduleId: string }
    >();
    if (payload.action === "toggle") {
      const sch = worker.schedules.find((s) => s.id === payload.scheduleId);
      if (!sch) throw invalid("Schedule not found.", 404);
      sch.enabled = !sch.enabled;
    } else if (payload.action === "create") {
      if (!payload.schedule?.name?.trim()) throw invalid("Schedule name is required.");
      worker.schedules.push({
        id: `sch-${++store.seq}`,
        name: payload.schedule.name.trim(),
        cron: payload.schedule.cron.trim() || "0 * * * *",
        cadenceLabel: payload.schedule.cadenceLabel.trim() || "Hourly",
        enabled: true,
        lastRunAt: new Date().toISOString(),
        nextRunAt: ahead(60),
        prompt: payload.schedule.prompt.trim() || "Run routine SLO check.",
      });
    }
    worker.updatedAt = new Date().toISOString();
    return worker;
  }),

  route("post", "/api/v1/workers/auto-deploy-rules", {}, async ({ body }) => {
    const store = getStore();
    const input = await body<AutoDeployRuleInput>();
    const now = new Date().toISOString();
    if (input.id) {
      const existing = store.autoDeployRules.find((r) => r.id === input.id);
      if (!existing) throw invalid("Auto-deploy rule not found.", 404);
      if (input.enabled !== undefined) existing.enabled = input.enabled;
      if (input.name !== undefined) existing.name = input.name.trim();
      if (input.channelPattern !== undefined) existing.channelPattern = input.channelPattern.trim();
      if (input.minAlertsPerWeek !== undefined) existing.minAlertsPerWeek = input.minAlertsPerWeek;
      if (input.defaultRunsLimit !== undefined) existing.defaultRunsLimit = input.defaultRunsLimit;
      existing.updatedAt = now;
    } else {
      if (!input.name?.trim() || !input.channelPattern?.trim()) {
        throw invalid("Rule name and channel pattern are required.");
      }
      store.autoDeployRules.unshift({
        id: `rule-${++store.seq}`,
        name: input.name.trim(),
        platform: input.platform ?? "all",
        channelPattern: input.channelPattern.trim(),
        minAlertsPerWeek: Math.max(1, Number(input.minAlertsPerWeek) || 5),
        defaultRunsLimit: Math.max(10, Number(input.defaultRunsLimit) || 150),
        enabled: input.enabled ?? true,
        matchedChannels: 2,
        updatedAt: now,
      });
    }
    return { rules: store.autoDeployRules };
  }),
];
