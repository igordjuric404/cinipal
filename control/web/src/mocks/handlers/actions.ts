import type { ActionActivity, PolicyMode } from "../../api/actions";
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
    action: row.action,
    connection: row.connection,
    status: row.status,
    investigation_id: row.investigation_id,
    proposed_at: row.proposed_at,
    decided_at: row.decided_at,
    approved_by: row.approved_by ? { id: row.approved_by.id, email: row.approved_by.email } : null,
    denial_reason: row.denial_reason,
  };
}

function buildAuditDetail(row: ActionActivity): ActivityAuditDetail {
  const identity = IDENTITIES.find((i) => i.id === selectedIdentityId) ?? IDENTITIES[0]!;
  const safeArgs = SAFE_AUDIT_ARGS[row.action] ?? {
    service: row.connection,
    action: row.action,
    dry_run: false,
  };
  const trail = [
    {
      timestamp: row.proposed_at,
      stage: "Proposed",
      actor: "Cinipal Agent",
      detail: `Proposed ${row.action} on ${row.connection} for ${row.investigation_id}.`,
    },
    {
      timestamp: row.proposed_at,
      stage: "Policy check",
      actor: "M03 Write Gate",
      detail: "Matched org policy: Require approval. Arguments passed M06 redaction scrubber.",
    },
  ];
  if (row.status === "approved" && row.decided_at) {
    trail.push({
      timestamp: row.decided_at,
      stage: "Approved & executed",
      actor: row.approved_by?.email ?? "Admin",
      detail: `Approved and executed as ${identity.label}. Exit 200 OK.`,
    });
  } else if (row.status === "denied" && row.decided_at) {
    trail.push({
      timestamp: row.decided_at,
      stage: "Denied",
      actor: "Policy Engine",
      detail: `Blocked execution (${row.denial_reason ?? "denied_by_operator"}).`,
    });
  } else if (row.status === "failed" && row.decided_at) {
    trail.push({
      timestamp: row.decided_at,
      stage: "Execution failed",
      actor: row.approved_by?.email ?? identity.label,
      detail: "Target endpoint returned 503 Service Unavailable after 2 retries.",
    });
  } else if (row.status === "expired") {
    trail.push({
      timestamp: row.proposed_at,
      stage: "Expired",
      actor: "Proposal TTL",
      detail: "Approval window (15m) elapsed with no operator decision.",
    });
  } else {
    trail.push({
      timestamp: row.proposed_at,
      stage: "Awaiting approval",
      actor: "Pending operator",
      detail: "Waiting for an authorized admin to approve or deny.",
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
  route("get", "/api/v1/actions/activity", ADMIN, ({ query }) =>
    all(
      db.activity
        .filter((row) =>
          (["action", "connection", "status"] as const).every((key) => !query.get(key) || row[key] === query.get(key)),
        )
        .map(publicActivityRow),
    ),
  ),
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
