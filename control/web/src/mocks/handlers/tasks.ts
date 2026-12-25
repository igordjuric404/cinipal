import type {
  AppStarterTemplate,
  PublishedApp,
  ScheduledTask,
  TaskDestination,
  TaskDestinationKind,
  TaskRun,
  TaskStatus,
  TaskToolPermission,
  TaskTriggerKind,
  ToolPermissionOverride,
} from "../../pages/tasks/api";
import { ACCOUNTS } from "../accounts";
import { db, type MockDb, nextId } from "../db";
import { all, find, invalid, route } from "../http";

const TASKS_BASE = "/api/v1/tasks";
const APPS_BASE = "/api/v1/apps";

interface TasksMockState {
  tasks: ScheduledTask[];
  apps: PublishedApp[];
  templates: AppStarterTemplate[];
}

const stateByDb = new WeakMap<MockDb, TasksMockState>();

function defaultToolPermissions(overrides: Partial<Record<string, ToolPermissionOverride>> = {}): TaskToolPermission[] {
  const base: Omit<TaskToolPermission, "override">[] = [
    { tool: "prometheus_query", label: "Prometheus PromQL (read)", workspace_default: "allow" },
    { tool: "loki_logs", label: "Loki LogQL (read)", workspace_default: "allow" },
    { tool: "github_read", label: "GitHub diffs & PR metadata", workspace_default: "allow" },
    { tool: "slack_post", label: "Post Slack report", workspace_default: "allow" },
    { tool: "orders_sync_fix", label: "Execute orders-sync remediation", workspace_default: "require_approval" },
    { tool: "disable_flag", label: "Toggle feature flags", workspace_default: "deny" },
  ];
  return base.map((item) => ({
    ...item,
    override: overrides[item.tool] ?? "inherit",
  }));
}

function buildInitialState(): TasksMockState {
  const now = Date.now();
  const ago = (minutes: number) => new Date(now - minutes * 60_000).toISOString();
  const ahead = (minutes: number) => new Date(now + minutes * 60_000).toISOString();
  const { admin, member } = ACCOUNTS;

  const tasks: ScheduledTask[] = [
    {
      id: "tsk-201",
      name: "Daily Commerce SLO & Price Freshness Digest",
      description:
        "Audits supplier price_age_seconds p95, orders-sync error budget burn, and open incident regressions every morning before EU business hours.",
      service: "orders-sync",
      status: "active",
      owner: admin.email,
      updated_at: ago(45),
      trigger: {
        kind: "cron",
        expression: "0 7 * * 1-5",
        label: "Weekdays at 07:00 UTC",
        next_run_at: ahead(60 * 11),
      },
      destinations: [
        { id: "dst-201-1", kind: "slack", target: "#commerce-oncall", enabled: true },
        { id: "dst-201-2", kind: "email", target: "sre-digest@cinipal.test", enabled: true },
      ],
      tool_permissions: defaultToolPermissions({
        orders_sync_fix: "deny",
      }),
      runs: [
        {
          id: "run-201-3",
          status: "warning",
          trigger_source: "scheduled",
          started_at: ago(60 * 4),
          duration_seconds: 24,
          summary: "Northwind supplier price freshness breached 15m SLO once after staging rollout; all other feeds healthy.",
          report_format: "html",
          delivered_to: ["Slack #commerce-oncall", "Email sre-digest@cinipal.test"],
          report_content: [
            "<div class='task-html-report'>",
            "<h3>Commerce SLO Morning Digest — prod-eu-west-1</h3>",
            "<div class='task-html-kpis'>",
            "<div><span>Availability (24h)</span><strong>99.94%</strong></div>",
            "<div><span>Price Age p95</span><strong>412s</strong></div>",
            "<div><span>Queue Lag Peak</span><strong>610 msgs</strong></div>",
            "<div><span>Active Issues</span><strong>2</strong></div>",
            "</div>",
            "<table><thead><tr><th>Supplier Feed</th><th>Max Age (24h)</th><th>Status</th></tr></thead><tbody>",
            "<tr><td>northwind-feed</td><td>1,240s</td><td>Warning (cache cold after deploy)</td></tr>",
            "<tr><td>contoso-catalog</td><td>48s</td><td>Healthy</td></tr>",
            "<tr><td>fabrikam-direct</td><td>61s</td><td>Healthy</td></tr>",
            "</tbody></table>",
            "<p><strong>Recommendation:</strong> Promote <code>orders-sync v2.14.4</code> (PR #418) to production after peak EU checkout.</p>",
            "</div>",
          ].join(""),
        },
        {
          id: "run-201-2",
          status: "succeeded",
          trigger_source: "scheduled",
          started_at: ago(60 * 28),
          duration_seconds: 19,
          summary: "All 3 supplier feeds stayed below 90s price age; error budget burn 0.4%.",
          report_format: "markdown",
          delivered_to: ["Slack #commerce-oncall", "Email sre-digest@cinipal.test"],
          report_content: [
            "# Commerce SLO Digest — Previous Day",
            "",
            "## Highlights",
            "- **Availability:** `99.99%` across `orders-sync` and `api-gateway`.",
            "- **Price freshness:** max `price_age_seconds` was **74s** across all suppliers.",
            "- **Kafka lag:** consumer group `orders-sync-v2` stayed under 35 messages.",
            "",
            "## Queries Run",
            "```promql",
            "max by (supplier) (price_age_seconds{env=\"prod-eu-west-1\"})",
            "```",
          ].join("\n"),
        },
      ],
    },
    {
      id: "tsk-202",
      name: "Post-Deploy Canary Verification",
      description:
        "Triggered automatically by GitHub deployment webhooks to compare 5xx rates, p99 latency, and Loki error bursts against the 30m baseline.",
      service: "api-gateway",
      status: "active",
      owner: member.email,
      updated_at: ago(90),
      trigger: {
        kind: "webhook",
        expression: "POST /hooks/github/deployment_status",
        label: "GitHub deployment_status webhook",
        next_run_at: null,
      },
      destinations: [
        { id: "dst-202-1", kind: "slack", target: "#deploy-verifications", enabled: true },
        { id: "dst-202-2", kind: "webhook", target: "https://hooks.internal/deploy-gate", enabled: true },
      ],
      tool_permissions: defaultToolPermissions({
        github_read: "allow",
        orders_sync_fix: "require_approval",
      }),
      runs: [
        {
          id: "run-202-1",
          status: "succeeded",
          trigger_source: "webhook",
          started_at: ago(42),
          duration_seconds: 31,
          summary: "orders-sync v2.14.4 (a9c31f4) passed canary verification in staging-eu-west-1 with zero regressions.",
          report_format: "markdown",
          delivered_to: ["Slack #deploy-verifications", "Webhook https://hooks.internal/deploy-gate"],
          report_content: [
            "# Canary Verification: orders-sync v2.14.4",
            "",
            "- **Commit:** `a9c31f4` (`PR #418`)",
            "- **Environment:** `staging-eu-west-1`",
            "- **5xx Delta:** `+0.00%` (baseline `0.02%`, canary `0.02%`)",
            "- **p99 Latency:** `142ms` (baseline `148ms`)",
            "",
            "## Verdict",
            "Canary passed all golden-signal gates and warm-up probe checks.",
          ].join("\n"),
        },
      ],
    },
    {
      id: "tsk-203",
      name: "Payment Webhook Signature Drift Triage",
      description:
        "Runs whenever PaymentWebhookFailures fires to check Vault key versions and verify whether a PSP rotation is in progress.",
      service: "payment-webhook",
      status: "paused",
      owner: admin.email,
      updated_at: ago(60 * 6),
      trigger: {
        kind: "alert",
        expression: "alertname=\"PaymentWebhookFailures\"",
        label: "Alert rule: PaymentWebhookFailures",
        next_run_at: null,
      },
      destinations: [
        { id: "dst-203-1", kind: "slack", target: "#payments-oncall", enabled: true },
      ],
      tool_permissions: defaultToolPermissions({
        orders_sync_fix: "allow",
      }),
      runs: [
        {
          id: "run-203-1",
          status: "succeeded",
          trigger_source: "alert",
          started_at: ago(60 * 36),
          duration_seconds: 15,
          summary: "Detected PSP key rotation; confirmed Vault secret v14 synced within 58 seconds.",
          report_format: "html",
          delivered_to: ["Slack #payments-oncall"],
          report_content: [
            "<div class='task-html-report'>",
            "<h3>Payment Webhook Rotation Check</h3>",
            "<p>Signature rejection burst lasted <strong>58 seconds</strong> and matched Vault secret version transition <code>v13 → v14</code>.</p>",
            "<ul><li>No customer settlements lost (all PSP retries succeeded with HTTP 200).</li><li>Linked issue: <code>ISS-103</code>.</li></ul>",
            "</div>",
          ].join(""),
        },
      ],
    },
  ];

  const apps: PublishedApp[] = [
    {
      id: "app-301",
      slug: "commerce-slo-scorecard",
      name: "Commerce SLO Scorecard",
      description:
        "Interactive executive & on-call scorecard tracking price freshness, Kafka intake lag, and weekly MTTR across commerce services.",
      category: "SLO Tracker",
      author: admin.email,
      pinned: true,
      published: true,
      share_url: "https://apps.cinipal.test/a/commerce-slo-scorecard",
      active_version: "v3",
      views_30d: 184,
      updated_at: ago(60 * 3),
      versions: [
        {
          version: "v3",
          summary: "Added Northwind supplier warm-up freshness breakdown and 7d burn-rate sparkline.",
          author: admin.email,
          created_at: ago(60 * 3),
        },
        {
          version: "v2",
          summary: "Included Kafka consumer rebalance count panel and CSV export.",
          author: member.email,
          created_at: ago(60 * 50),
        },
        {
          version: "v1",
          summary: "Initial SLO scorecard published from scheduled digest task.",
          author: admin.email,
          created_at: ago(60 * 140),
        },
      ],
    },
    {
      id: "app-302",
      slug: "deploy-health-comparator",
      name: "Deploy Health Comparator",
      description:
        "Side-by-side comparison of pre-deploy vs post-deploy Prometheus metrics, Loki error signatures, and Envoy 5xx rates.",
      category: "Dashboard",
      author: member.email,
      pinned: false,
      published: true,
      share_url: "https://apps.cinipal.test/a/deploy-health-comparator",
      active_version: "v2",
      views_30d: 96,
      updated_at: ago(60 * 18),
      versions: [
        {
          version: "v2",
          summary: "Added automatic diff highlighting for p99 latency regressions > 15%.",
          author: member.email,
          created_at: ago(60 * 18),
        },
        {
          version: "v1",
          summary: "Baseline canary vs production comparator.",
          author: member.email,
          created_at: ago(60 * 96),
        },
      ],
    },
    {
      id: "app-303",
      slug: "webhook-key-rotation-runbook",
      name: "Webhook Key Rotation Workbench",
      description:
        "Guided operator app for verifying Vault signing-key versions, testing HMAC payloads, and watching retry queues drain.",
      category: "Runbook App",
      author: admin.email,
      pinned: false,
      published: false,
      share_url: "https://apps.cinipal.test/a/webhook-key-rotation-runbook",
      active_version: "v1",
      views_30d: 27,
      updated_at: ago(60 * 72),
      versions: [
        {
          version: "v1",
          summary: "Initial guided runbook app for payment-webhook rotations.",
          author: admin.email,
          created_at: ago(60 * 72),
        },
      ],
    },
  ];

  const templates: AppStarterTemplate[] = [
    {
      id: "tpl-slo",
      name: "Service SLO Scorecard",
      category: "SLO Tracker",
      description: "Track 7-day and 30-day availability, latency budgets, and top burn-rate alerts for any service.",
      highlights: ["Auto-wired PromQL widgets", "Burn-rate status pills", "Slack share snapshot"],
    },
    {
      id: "tpl-kafka",
      name: "Kafka Consumer Lag Explorer",
      category: "Triage Tool",
      description: "Inspect per-partition lag, rebalance frequency, and consumer pod GC pause correlation.",
      highlights: ["12-partition lag heatmap", "Rebalance timeline", "Runbook deep links"],
    },
    {
      id: "tpl-postmortem",
      name: "Post-Incident Action Tracker",
      category: "Runbook App",
      description: "Aggregate linked PRs, scheduled follow-ups, and verification status across open issues.",
      highlights: ["Follow-up completion bar", "Owner grouping", "Weekly digest export"],
    },
  ];

  return { tasks, apps, templates };
}

function getState(): TasksMockState {
  let state = stateByDb.get(db);
  if (!state) {
    state = buildInitialState();
    stateByDb.set(db, state);
  }
  return state;
}

export const handlers = [
  route("get", TASKS_BASE, {}, ({ query }) => {
    const trigger = query.get("trigger") as TaskTriggerKind | null;
    const status = query.get("status") as TaskStatus | null;
    const q = query.get("q")?.trim().toLowerCase();
    const filtered = getState().tasks.filter((task) => {
      if (trigger && task.trigger.kind !== trigger) return false;
      if (status && task.status !== status) return false;
      if (q) {
        const hay = `${task.name} ${task.description} ${task.service} ${task.trigger.expression}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    return all(filtered);
  }),

  route("get", `${TASKS_BASE}/:id`, {}, ({ params }) => {
    return find(getState().tasks, params.id, "task");
  }),

  route("post", TASKS_BASE, { status: 201 }, async ({ body, me }) => {
    const input = await body<{
      name?: string;
      description?: string;
      service?: string;
      trigger_kind?: TaskTriggerKind;
      trigger_expression?: string;
      destination_kind?: TaskDestinationKind;
      destination_target?: string;
    }>();
    const name = input.name?.trim();
    if (!name) throw invalid("Task name is required.");
    const kind = input.trigger_kind ?? "cron";
    const expression = input.trigger_expression?.trim() || (kind === "cron" ? "0 9 * * *" : "POST /hooks/custom");
    const destKind = input.destination_kind ?? "slack";
    const destTarget = input.destination_target?.trim() || "#incidents";
    const now = new Date().toISOString();
    const task: ScheduledTask = {
      id: nextId("tsk"),
      name,
      description: input.description?.trim() || "Automated operational verification task.",
      service: input.service?.trim() || "orders-sync",
      status: "active",
      owner: me.email,
      updated_at: now,
      trigger: {
        kind,
        expression,
        label:
          kind === "cron"
            ? `Schedule: ${expression}`
            : kind === "webhook"
              ? `Webhook: ${expression}`
              : `Alert rule: ${expression}`,
        next_run_at: kind === "cron" ? new Date(Date.now() + 60 * 60_000).toISOString() : null,
      },
      destinations: [{ id: nextId("dst"), kind: destKind, target: destTarget, enabled: true }],
      tool_permissions: defaultToolPermissions(),
      runs: [],
    };
    getState().tasks.unshift(task);
    return task;
  }),

  route("put", `${TASKS_BASE}/:id/status`, {}, async ({ params, body }) => {
    const task = find(getState().tasks, params.id, "task");
    const input = await body<{ status?: TaskStatus }>();
    if (input.status !== "active" && input.status !== "paused") {
      throw invalid("Status must be active or paused.");
    }
    task.status = input.status;
    task.updated_at = new Date().toISOString();
    return task;
  }),

  route("post", `${TASKS_BASE}/:id/run`, { status: 201 }, ({ params }) => {
    const task = find(getState().tasks, params.id, "task");
    const now = new Date().toISOString();
    const delivered = task.destinations
      .filter((d) => d.enabled)
      .map((d) => `${d.kind === "slack" ? "Slack" : d.kind === "email" ? "Email" : "Webhook"} ${d.target}`);
    const run: TaskRun = {
      id: nextId("run"),
      status: "succeeded",
      trigger_source: "manual",
      started_at: now,
      duration_seconds: 14,
      summary: `Manual run completed for ${task.service}: all golden signals within SLO thresholds.`,
      report_format: "markdown",
      delivered_to: delivered,
      report_content: [
        `# Manual Run Report — ${task.name}`,
        "",
        `- **Service:** \`${task.service}\``,
        `- **Trigger:** Manual ("Run now")`,
        `- **Outcome:** All checks passed with zero error-budget regression.`,
        "",
        "## Checks Executed",
        "- Prometheus error rate `rate(http_requests_total{status=~\"5..\"}[5m])`: **0.01%**",
        "- Loki critical log lines (15m): **0**",
        `- Delivered to: ${delivered.length > 0 ? delivered.join(", ") : "No active destinations"}`,
      ].join("\n"),
    };
    task.runs.unshift(run);
    task.updated_at = now;
    return { task, run };
  }),

  route("put", `${TASKS_BASE}/:id/destinations`, {}, async ({ params, body }) => {
    const task = find(getState().tasks, params.id, "task");
    const input = await body<{ destinations?: TaskDestination[] }>();
    if (!Array.isArray(input.destinations)) throw invalid("destinations array is required.");
    task.destinations = input.destinations.map((dest) => ({
      id: dest.id || nextId("dst"),
      kind: dest.kind,
      target: dest.target.trim(),
      enabled: Boolean(dest.enabled),
    }));
    task.updated_at = new Date().toISOString();
    return task;
  }),

  route("put", `${TASKS_BASE}/:id/permissions`, {}, async ({ params, body }) => {
    const task = find(getState().tasks, params.id, "task");
    const input = await body<{ permissions?: { tool: string; override: ToolPermissionOverride }[] }>();
    if (!Array.isArray(input.permissions)) throw invalid("permissions array is required.");
    const map = new Map(input.permissions.map((p) => [p.tool, p.override]));
    task.tool_permissions = task.tool_permissions.map((perm) => ({
      ...perm,
      override: map.get(perm.tool) ?? perm.override,
    }));
    task.updated_at = new Date().toISOString();
    return task;
  }),

  // Published Apps routes
  route("get", APPS_BASE, {}, () => {
    const state = getState();
    const sorted = [...state.apps].sort((a, b) => {
      if (a.pinned !== b.pinned) return a.pinned ? -1 : 1;
      return Date.parse(b.updated_at) - Date.parse(a.updated_at);
    });
    return { apps: sorted, templates: state.templates };
  }),

  route("put", `${APPS_BASE}/:id/pin`, {}, async ({ params, body }) => {
    const app = find(getState().apps, params.id, "app");
    const input = await body<{ pinned?: boolean }>();
    if (typeof input.pinned !== "boolean") throw invalid("pinned boolean is required.");
    app.pinned = input.pinned;
    app.updated_at = new Date().toISOString();
    return app;
  }),

  route("post", `${APPS_BASE}/:id/publish`, {}, async ({ params, body }) => {
    const app = find(getState().apps, params.id, "app");
    const input = await body<{ published?: boolean }>();
    if (typeof input.published !== "boolean") throw invalid("published boolean is required.");
    app.published = input.published;
    app.updated_at = new Date().toISOString();
    return app;
  }),

  route("post", `${APPS_BASE}/:id/rollback`, {}, async ({ params, body, me }) => {
    const app = find(getState().apps, params.id, "app");
    const input = await body<{ version?: string }>();
    const target = app.versions.find((v) => v.version === input.version);
    if (!target) throw invalid("Target version does not exist.", 404);
    if (app.active_version === target.version) return app;
    const prev = app.active_version;
    app.active_version = target.version;
    const now = new Date().toISOString();
    app.updated_at = now;
    app.versions.unshift({
      version: `v${app.versions.length + 1}`,
      summary: `Rolled back from ${prev} to ${target.version}: ${target.summary}`,
      author: me.email,
      created_at: now,
      rolled_back_from: prev,
    });
    app.active_version = app.versions[0]!.version;
    return app;
  }),

  route("post", `${APPS_BASE}/from-template`, { status: 201 }, async ({ body, me }) => {
    const state = getState();
    const input = await body<{ template_id?: string }>();
    const tpl = state.templates.find((t) => t.id === input.template_id);
    if (!tpl) throw invalid("Template not found.", 404);
    const id = nextId("app");
    const slug = `${tpl.name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-${id.slice(-3)}`;
    const now = new Date().toISOString();
    const created: PublishedApp = {
      id,
      slug,
      name: tpl.name,
      description: tpl.description,
      category: tpl.category,
      author: me.email,
      pinned: false,
      published: true,
      share_url: `https://apps.cinipal.test/a/${slug}`,
      active_version: "v1",
      views_30d: 1,
      updated_at: now,
      versions: [
        {
          version: "v1",
          summary: `Created from starter template "${tpl.name}".`,
          author: me.email,
          created_at: now,
        },
      ],
    };
    state.apps.unshift(created);
    return created;
  }),
];
