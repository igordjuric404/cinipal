import { HttpResponse } from "msw";
import {
  ACTIVITY_STATUSES,
  ACTIVITY_STATUS_LABELS,
  type ActionActivity,
  type ActivityStatus,
  type PolicyMode,
} from "../../api/actions";
import type {
  ActionsMatrixConfig,
  ActivityAuditDetail,
  IntegrationToolPermission,
  MatrixPermission,
  RunAsIdentity,
} from "../../pages/actions/opsApi";
import { db } from "../db";
import { all, invalid, notFound, route } from "../http";

const ADMIN = { permission: "actions.policy" } as const;
const MODES: PolicyMode[] = ["blocked", "needs_approval", "always_allow"];
const MATRIX_MODES: MatrixPermission[] = ["allow", "require_approval", "deny"];

const IDENTITIES: RunAsIdentity[] = [
  {
    id: "svc-cinipal-ro",
    label: "Cinipal Service Account (least-privilege)",
    description: "Executes approved remediations with scoped service credentials audited per proposal ID.",
    scope_summary: "orders-sync:restart, cache:rebuild, grafana:read",
  },
  {
    id: "delegated-approver",
    label: "Approving Operator (delegated OIDC)",
    description: "Inherits the approving human's RBAC role and logs their email as the execution principal.",
    scope_summary: "Per-approver RBAC + Slack identity link required",
  },
  {
    id: "oncall-bot",
    label: "On-call Escalation Bot (break-glass)",
    description: "Dedicated incident-channel principal with short-lived 15m STS tokens for P1/P2 pages.",
    scope_summary: "k8s:rollout-restart, pagerduty:ack, github:revert-pr",
  },
];

let selectedIdentityId = "svc-cinipal-ro";

let matrixTools: IntegrationToolPermission[] = [
  {
    id: "tool-grafana-logs",
    integration: "Grafana",
    tool: "query_logs",
    title: "Query Loki logs & Prometheus metrics",
    access: "read",
    permission: "allow",
    disabled_choices: [
      {
        choice: "deny",
        reason: "Read-only telemetry is required for baseline incident triage.",
      },
    ],
    catalog_action: "query_logs",
  },
  {
    id: "tool-k8s-restart-deploy",
    integration: "Kubernetes",
    tool: "kubectl_rollout_restart",
    title: "Restart deployment",
    access: "write",
    permission: "require_approval",
    disabled_choices: [
      {
        choice: "allow",
        reason: "Write actions require human approval under org M03 write-gate policy.",
      },
    ],
  },
  {
    id: "tool-datadog-query",
    integration: "Datadog",
    tool: "dd_query_monitors",
    title: "Query Datadog monitors & APM traces",
    access: "read",
    permission: "allow",
    disabled_choices: [
      {
        choice: "deny",
        reason: "Monitor read access is required for alert correlation.",
      },
    ],
  },
  {
    id: "tool-pd-ack",
    integration: "PagerDuty",
    tool: "pd_ack_incident",
    title: "Acknowledge PagerDuty incident",
    access: "write",
    permission: "require_approval",
    disabled_choices: [
      {
        choice: "allow",
        reason: "Escalation state changes require operator confirmation.",
      },
    ],
  },
  {
    id: "tool-aws-scale",
    integration: "AWS",
    tool: "aws_asg_set_capacity",
    title: "Adjust Auto Scaling Group capacity",
    access: "write",
    permission: "deny",
    disabled_choices: [
      {
        choice: "allow",
        reason: "Cloud capacity mutations cannot be auto-allowed in unattended mode.",
      },
    ],
  },
  {
    id: "tool-k8s-describe",
    integration: "Kubernetes",
    tool: "kubectl_describe_pod",
    title: "Inspect pod events & rollout status",
    access: "read",
    permission: "allow",
    disabled_choices: [],
  },
  {
    id: "tool-k8s-rollback",
    integration: "Kubernetes",
    tool: "kubectl_rollout_undo",
    title: "Roll back deployment revision",
    access: "write",
    permission: "require_approval",
    disabled_choices: [
      {
        choice: "allow",
        reason: "Cluster mutations require interactive approval in #incidents or web.",
      },
    ],
  },
  {
    id: "tool-github-revert",
    integration: "GitHub",
    tool: "open_revert_pr",
    title: "Open draft revert pull request",
    access: "write",
    permission: "require_approval",
    disabled_choices: [],
  },
];

const SAFE_AUDIT_ARGS: Record<string, Record<string, string | number | boolean>> = {
  restart_consumer: {
    service: "orders-sync",
    consumer_group: "orders-ingest-v2",
    graceful_timeout_s: 30,
    dry_run: false,
  },
  rebuild_price_cache: {
    service: "orders-sync",
    supplier: "northwind",
    invalidate_stale_only: true,
  },
  reload_signing_key: {
    service: "payment-webhook",
    key_slot: "secondary-2026-12",
    verify_signature: true,
  },
  disable_flag: {
    service: "orders-sync",
    flag_key: "checkout.fast_quote_v3",
    scope: "production",
  },
};

/** Never expose raw tool arguments or extra fields on activity rows (M06 redaction boundary). */
function publicActivityRow(row: ActionActivity): ActionActivity {
  return {
    id: row.id,
    time: row.time,
    integration: row.integration,
    action: row.action,
    investigation_id: row.investigation_id,
    requested_by: row.requested_by,
    status: row.status,
    approver_id: row.approver_id,
    outcome: row.outcome,
    denial_reason: row.denial_reason ?? null,
  };
}

const MAX_RANGE_DAYS = 90;
const DAY_MS = 24 * 60 * 60 * 1000;
const DATE_ONLY_RE = /^\d{4}-\d{2}-\d{2}$/;

function parseDateBound(raw: string, isEnd: boolean): { ms: number; dateOnly: boolean } {
  const text = raw.trim();
  if (DATE_ONLY_RE.test(text)) {
    const ms = Date.parse(`${text}T00:00:00.000Z`);
    if (Number.isNaN(ms)) throw invalid(`Invalid ${isEnd ? "end" : "start"} date.`);
    return { ms, dateOnly: true };
  }
  const ms = Date.parse(text);
  if (Number.isNaN(ms)) throw invalid(`Invalid ${isEnd ? "end" : "start"} date/time.`);
  return { ms, dateOnly: false };
}

function resolveMockRange(query: URLSearchParams): { startMs: number; endMs: number; endExclusive: boolean } {
  const nowMs = Date.now();
  const maxMs = MAX_RANGE_DAYS * DAY_MS;
  const daysRaw = query.get("days");
  if (daysRaw) {
    const days = Number(daysRaw);
    if (!Number.isFinite(days) || days < 1) throw invalid("Date range must be at least 1 day.");
    if (days > MAX_RANGE_DAYS) throw invalid(`Date range cannot exceed ${MAX_RANGE_DAYS} days.`);
    return { startMs: nowMs - days * DAY_MS, endMs: nowMs, endExclusive: false };
  }

  const startRaw = query.get("start");
  const endRaw = query.get("end");
  if (!startRaw && !endRaw) {
    return { startMs: nowMs - maxMs, endMs: nowMs, endExclusive: false };
  }

  const startBound = startRaw ? parseDateBound(startRaw, false) : null;
  const endBound = endRaw ? parseDateBound(endRaw, true) : null;

  if (startBound && endBound) {
    if (startBound.dateOnly && endBound.dateOnly) {
      if (endBound.ms < startBound.ms) throw invalid("End date must be on or after start date.");
      if (endBound.ms - startBound.ms > maxMs) throw invalid(`Date range cannot exceed ${MAX_RANGE_DAYS} days.`);
      return { startMs: startBound.ms, endMs: endBound.ms + DAY_MS, endExclusive: true };
    }
    const effEnd = endBound.dateOnly ? endBound.ms + DAY_MS : endBound.ms;
    if (effEnd < startBound.ms) throw invalid("End time must be on or after start time.");
    if (effEnd - startBound.ms > maxMs) throw invalid(`Date range cannot exceed ${MAX_RANGE_DAYS} days.`);
    return { startMs: startBound.ms, endMs: effEnd, endExclusive: endBound.dateOnly };
  }

  if (startBound) {
    if (nowMs < startBound.ms) throw invalid("Start time cannot be in the future.");
    if (nowMs - startBound.ms > maxMs) throw invalid(`Date range cannot exceed ${MAX_RANGE_DAYS} days.`);
    return { startMs: startBound.ms, endMs: nowMs, endExclusive: false };
  }

  const endVal = endBound!;
  if (endVal.dateOnly) {
    return { startMs: endVal.ms - maxMs, endMs: endVal.ms + DAY_MS, endExclusive: true };
  }
  return { startMs: endVal.ms - maxMs, endMs: endVal.ms, endExclusive: false };
}

function filterActivityRows(query: URLSearchParams): ActionActivity[] {
  const statusRaw = query.get("status")?.trim().toLowerCase() ?? "";
  if (statusRaw && !(ACTIVITY_STATUSES as readonly string[]).includes(statusRaw)) {
    throw invalid(`Unknown status ${statusRaw}.`);
  }
  const statusFilter = statusRaw as ActivityStatus | "";
  const requesterFilter = (query.get("requester") ?? query.get("requested_by") ?? "").trim().toLowerCase();
  const actionFilter = (query.get("action") ?? "").trim().toLowerCase();
  const integrationFilter = (query.get("integration") ?? query.get("connection") ?? "").trim().toLowerCase();
  const { startMs, endMs, endExclusive } = resolveMockRange(query);

  return db.activity
    .filter((row) => {
      const ts = Date.parse(row.time);
      if (Number.isNaN(ts) || ts < startMs) return false;
      if (endExclusive ? ts >= endMs : ts > endMs) return false;
      if (statusFilter && row.status !== statusFilter) return false;
      if (requesterFilter && row.requested_by.trim().toLowerCase() !== requesterFilter) return false;
      if (actionFilter && row.action.trim().toLowerCase() !== actionFilter) return false;
      if (integrationFilter && row.integration.trim().toLowerCase() !== integrationFilter) return false;
      return true;
    })
    .map(publicActivityRow);
}

function csvCell(value: string): string {
  if (/[",\r\n]/.test(value)) {
    return `"${value.replace(/"/g, '""')}"`;
  }
  return value;
}

function buildMockActivityCsv(rows: ActionActivity[]): string {
  const header = [
    "Time (UTC)",
    "Integration",
    "Action",
    "Investigation",
    "Requested by",
    "Status",
    "Approver",
    "Outcome",
  ];
  const lines = [header.map(csvCell).join(",")];
  for (const row of rows) {
    lines.push(
      [
        row.time,
        row.integration,
        row.action,
        row.investigation_id,
        row.requested_by,
        ACTIVITY_STATUS_LABELS[row.status],
        row.approver_id ?? "",
        row.outcome ?? "",
      ]
        .map(csvCell)
        .join(","),
    );
  }
  return `${lines.join("\r\n")}\r\n`;
}

function buildAuditDetail(row: ActionActivity): ActivityAuditDetail {
  const identity = IDENTITIES.find((i) => i.id === selectedIdentityId) ?? IDENTITIES[0]!;
  const safeArgs = SAFE_AUDIT_ARGS[row.action] ?? {
    service: row.integration,
    action: row.action,
    dry_run: false,
  };
  const trail = [
    {
      timestamp: row.time,
      stage: "Proposed",
      actor: row.requested_by || "Cinipal Agent",
      detail: `Proposed ${row.action} on ${row.integration} for ${row.investigation_id}.`,
    },
    {
      timestamp: row.time,
      stage: "Policy check",
      actor: "M03 Write Gate",
      detail: "Matched org policy: Require approval. Arguments passed M06 redaction scrubber.",
    },
  ];
  if (row.status === "executed") {
    trail.push({
      timestamp: row.time,
      stage: "Approved & executed",
      actor: row.approver_id ?? "Admin",
      detail: `Approved and executed as ${identity.label}. Outcome: ${row.outcome ?? "applied"}.`,
    });
  } else if (row.status === "blocked") {
    trail.push({
      timestamp: row.time,
      stage: "Blocked",
      actor: "Policy Engine",
      detail: `Blocked execution (${row.denial_reason ?? "policy_blocked"}).`,
    });
  } else if (row.status === "dismissed") {
    trail.push({
      timestamp: row.time,
      stage: "Dismissed",
      actor: row.approver_id ?? "Admin",
      detail: "Dismissed by operator.",
    });
  } else if (row.status === "failed") {
    trail.push({
      timestamp: row.time,
      stage: "Execution failed",
      actor: row.approver_id ?? identity.label,
      detail: "Target endpoint returned 503 Service Unavailable after 2 retries.",
    });
  } else if (row.status === "expired") {
    trail.push({
      timestamp: row.time,
      stage: "Expired",
      actor: "Proposal TTL",
      detail: "Approval window (15m) elapsed with no operator decision.",
    });
  } else if (row.status === "running") {
    trail.push({
      timestamp: row.time,
      stage: "Running",
      actor: row.approver_id ?? identity.label,
      detail: "Approved and executing against target integration.",
    });
  } else {
    trail.push({
      timestamp: row.time,
      stage: "Needs approval",
      actor: "Pending operator",
      detail: "Waiting for an authorized admin to approve or dismiss.",
    });
  }

  return {
    id: row.id,
    runs_as: identity.label,
    redacted_arguments: safeArgs,
    redacted_fields: ["authorization", "api_token", "signing_secret"],
    policy_snapshot: "require_approval (M03 write gate)",
    audit_trail: trail,
  };
}

export const handlers = [
  route("get", "/api/v1/actions/policies", ADMIN, () => all(db.policies)),
  route("put", "/api/v1/actions/policies/:action", ADMIN, async ({ params, body }) => {
    const row = db.policies.find((policy) => policy.action === params.action);
    if (!row) throw notFound("action");
    const { policy } = await body<{ policy: PolicyMode }>();
    if (!MODES.includes(policy)) throw invalid("Unknown policy.");
    row.policy = policy;
    return row;
  }),
  route("get", "/api/v1/actions/activity", ADMIN, ({ query }) => all(filterActivityRows(query))),
  route("post", "/api/v1/actions/approvals/:id/dismiss", ADMIN, ({ params }) => {
    const row = db.activity.find((item) => item.id === params.id);
    if (!row) throw notFound("approval request");
    if (row.status !== "needs_approval") throw invalid("This approval request has already been decided.", 409);
    row.status = "dismissed";
    return { id: row.id, state: row.status };
  }),
  route("get", "/api/v1/activity", ADMIN, ({ query }) => all(filterActivityRows(query))),
  route("get", "/api/v1/activity.csv", ADMIN, ({ query }) => {
    const csv = buildMockActivityCsv(filterActivityRows(query));
    return new HttpResponse(csv, {
      status: 200,
      headers: {
        "Content-Type": "text/csv; charset=utf-8",
        "Content-Disposition": 'attachment; filename="activity.csv"',
      },
    });
  }),
  route("get", "/api/v1/actions/activity.csv", ADMIN, ({ query }) => {
    const csv = buildMockActivityCsv(filterActivityRows(query));
    return new HttpResponse(csv, {
      status: 200,
      headers: {
        "Content-Type": "text/csv; charset=utf-8",
        "Content-Disposition": 'attachment; filename="activity.csv"',
      },
    });
  }),
  route("get", "/api/v1/actions/activity/:id/audit", ADMIN, ({ params }) => {
    const row = db.activity.find((item) => item.id === params.id);
    if (!row) throw notFound("activity");
    return buildAuditDetail(publicActivityRow(row));
  }),
  route("get", "/api/v1/actions/matrix", ADMIN, (): ActionsMatrixConfig => ({
    runs_as_identity_id: selectedIdentityId,
    identities: IDENTITIES,
    tools: matrixTools,
  })),
  route("put", "/api/v1/actions/matrix/tools/:id", ADMIN, async ({ params, body }) => {
    const tool = matrixTools.find((item) => item.id === params.id);
    if (!tool) throw notFound("tool");
    const { permission } = await body<{ permission: MatrixPermission }>();
    if (!MATRIX_MODES.includes(permission)) throw invalid("Unknown permission mode.");
    const disabled = tool.disabled_choices.find((choice) => choice.choice === permission);
    if (disabled) throw invalid(disabled.reason, 422);
    tool.permission = permission;
    return tool;
  }),
  route("put", "/api/v1/actions/matrix/identity", ADMIN, async ({ body }) => {
    const { runs_as_identity_id } = await body<{ runs_as_identity_id: string }>();
    if (!IDENTITIES.some((item) => item.id === runs_as_identity_id)) {
      throw invalid("Unknown execution identity.");
    }
    selectedIdentityId = runs_as_identity_id;
    return { runs_as_identity_id: selectedIdentityId };
  }),
];
