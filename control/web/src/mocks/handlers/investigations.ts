import { ApiError } from "../../api/client";
import type {
  Alert,
  Citation,
  Extraction,
  Investigation,
  InvestigationDetail,
  InvestigationSource,
} from "../../api/investigations";
import type {
  ActionProposal,
  AlertLabels,
  CitationPreview,
  DepthMode,
  EnrichedAlert,
  EnrichedCitation,
  EnrichedInvestigation,
  EnrichedInvestigationDetail,
  EscalationDecision,
  FollowUpItem,
  ParityStartInvestigation,
  PostmortemDraft,
  SeverityLevel,
  SteerItem,
  SubAgentActivity,
  TimelineEntry,
  TrackedIssue,
  TriageResult,
} from "../../pages/investigations/types";
import { type Account, person } from "../accounts";
import { db, type MockDb, nextId } from "../db";
import { all, find, invalid, notFound, paged, route } from "../http";
import { createIssueFromInvestigation, unlinkInvestigationFromIssue } from "./issues";

const BASE = "/api/v1/investigations";
const RUN = { permission: "investigations.run" } as const;

interface InvestigationExtras {
  severity: SeverityLevel;
  depth_mode: DepthMode;
  confidence: number;
  alert_labels: AlertLabels;
  skills: string[];
  reference_time: string | null;
  timezone: string | null;
  tracked_issue: TrackedIssue | null;
  parent_investigation_id: string | null;
  parent_id: string | null;
  reinvestigation_of: string | null;
  triage: TriageResult;
  escalation: EscalationDecision;
  agents: SubAgentActivity[];
  timeline: TimelineEntry[];
  action_proposals: ActionProposal[];
  followups: FollowUpItem[];
  steers: SteerItem[];
  my_feedback_note: string | null;
}

interface ParityState {
  extras: Map<string, InvestigationExtras>;
}

const stateByDb = new WeakMap<MockDb, ParityState>();

function getState(): ParityState {
  let state = stateByDb.get(db);
  if (!state) {
    state = { extras: new Map() };
    stateByDb.set(db, state);
  }
  return state;
}

function defaultAlertLabels(service: string | null, alertId: string | null, id: string): AlertLabels {
  if (service === "payment-webhook") {
    return {
      source: "grafana",
      namespace: "prod-payments",
      cluster: "eu-west-1a",
      rule_id: alertId === "alert-2" ? "rule-pay-webhook-5xx" : `rule-pay-${id.slice(-4)}`,
    };
  }
  return {
    source: alertId ? "grafana" : "prometheus",
    namespace: "prod-orders",
    cluster: "eu-west-1a",
    rule_id:
      alertId === "alert-3"
        ? "rule-orders-queue-backlog"
        : alertId === "alert-1"
          ? "rule-orders-stale-prices"
          : `rule-orders-${id.slice(-4)}`,
  };
}

function ensureExtras(row: InvestigationDetail): InvestigationExtras {
  const state = getState();
  const existing = state.extras.get(row.id);
  if (existing) return existing;

  const createdMs = Date.parse(row.created_at) || Date.now();
  const offsetIso = (deltaSec: number) => new Date(createdMs + deltaSec * 1000).toISOString();
  const labels = defaultAlertLabels(row.service, row.alert_id, row.id);

  let severity: SeverityLevel = "warning";
  let depth_mode: DepthMode = "default";
  let confidence = 86;

  if (row.id === "inv-1007") {
    severity = "critical";
    depth_mode = "default";
    confidence = 78;
  } else if (row.id === "inv-1006") {
    severity = "warning";
    depth_mode = "default";
    confidence = 94;
  } else if (row.id === "inv-1005") {
    severity = "info";
    depth_mode = "lightning";
    confidence = 98;
  } else if (row.id === "inv-1004") {
    severity = "critical";
    depth_mode = "default";
    confidence = 41;
  } else {
    const num = Number.parseInt(row.id.replace(/\D/g, ""), 10) || 0;
    severity = num % 5 === 0 ? "critical" : num % 3 === 0 ? "info" : "warning";
    depth_mode = num % 3 === 0 ? "lightning" : "default";
    confidence = 82 + (num % 15);
  }

  const agents: SubAgentActivity[] =
    row.status === "running"
      ? [
          {
            id: "ag-logs",
            name: "Logs Agent",
            role: "Loki log correlation",
            status: "running",
            current_step: "Scanning orders-sync consumer heartbeats and offset commits",
            findings_count: 2,
            started_at: offsetIso(4),
            elapsed_seconds: 38,
          },
          {
            id: "ag-metrics",
            name: "Metrics Agent",
            role: "Prometheus anomaly scan",
            status: "running",
            current_step: "Comparing consumer lag against partition throughput baseline",
            findings_count: 1,
            started_at: offsetIso(5),
            elapsed_seconds: 37,
          },
          {
            id: "ag-deploy",
            name: "Change Agent",
            role: "Recent deploys & config diffs",
            status: "completed",
            current_step: "Verified no new deploy in the last 4 hours",
            findings_count: 1,
            started_at: offsetIso(6),
            elapsed_seconds: 19,
          },
          {
            id: "ag-kb",
            name: "Runbook Agent",
            role: "Knowledge base & past incidents",
            status: "queued",
            current_step: "Waiting for consumer lag confirmation to match runbook",
            findings_count: 0,
            started_at: offsetIso(12),
            elapsed_seconds: 0,
          },
        ]
      : [
          {
            id: "ag-logs",
            name: "Logs Agent",
            role: "Loki log correlation",
            status: "completed",
            current_step: "Correlated cache rebuild error with deploy #4182",
            findings_count: Math.max(1, row.evidence.filter((e) => e.source === "loki").length),
            started_at: offsetIso(3),
            elapsed_seconds: 14,
          },
          {
            id: "ag-metrics",
            name: "Metrics Agent",
            role: "Prometheus anomaly scan",
            status: "completed",
            current_step: "Measured metric drift and SLA threshold breach",
            findings_count: Math.max(1, row.evidence.filter((e) => e.source === "prometheus").length),
            started_at: offsetIso(4),
            elapsed_seconds: 11,
          },
          {
            id: "ag-deploy",
            name: "Change Agent",
            role: "Recent deploys & config diffs",
            status: "completed",
            current_step: "Matched timestamp against release pipeline",
            findings_count: 1,
            started_at: offsetIso(5),
            elapsed_seconds: 9,
          },
        ];

  const action_proposals: ActionProposal[] =
    row.id === "inv-1007"
      ? [
          {
            id: "prop-6",
            action: "restart_consumer",
            title: "Restart orders-sync queue consumer",
            connection: "orders-sync",
            exact_change: 'POST /admin/fix/restart-consumer {"group":"orders-sync-v2","graceful_drain":true}',
            reason: "Consumer heartbeat stopped 11 minutes ago while ingress stayed flat at 42 orders/min.",
            evidence_ids: ["ev-1", "ev-2"],
            risk: "medium",
            reversibility: "Reversible — consumer resumes from last committed Kafka offset with zero message loss.",
            status: "pending",
            decided_by: null,
            decided_at: null,
          },
        ]
      : row.id === "inv-1006"
        ? [
            {
              id: "prop-5",
              action: "rebuild_price_cache",
              title: "Rebuild northwind supplier price cache",
              connection: "orders-sync",
              exact_change: 'POST /admin/fix/rebuild-price-cache {"supplier":"northwind","force":true}',
              reason: "Post-deploy cache warmup failed, leaving northwind prices 47 minutes stale (SLA limit: 15m).",
              evidence_ids: ["ev-3", "ev-4"],
              risk: "low",
              reversibility: "Safe & idempotent — refreshes Redis keys in place without interrupting live reads.",
              status: "pending",
              decided_by: null,
              decided_at: null,
            },
          ]
        : [];

  const triage: TriageResult =
    row.id === "inv-1007"
      ? {
          verdict: "needs_investigation",
          summary: "Queue depth crossed 5,000 messages in prod-orders; auto-triage escalated to deep RCA.",
          continued: false,
          duration_seconds: 14,
        }
      : row.id === "inv-1005"
        ? {
            verdict: "auto_resolved",
            summary: "Scheduled signature audit passed with zero rejected callbacks.",
            continued: false,
            duration_seconds: 9,
          }
        : {
            verdict: "escalated",
            summary: "Auto-triage matched StalePrices SLA breach (>15m) and escalated to full investigation.",
            continued: false,
            duration_seconds: 18,
          };

  const escalation: EscalationDecision =
    row.id === "inv-1007"
      ? {
          decision: "escalate",
          reason: "Sustained consumer stall with growing backlog impacts checkout fulfillment SLO.",
          cited_evidence_ids: ["ev-1", "ev-2"],
          decided_at: offsetIso(16),
          latency_seconds: 16,
          target_team: "orders-oncall",
          feedback: null,
        }
      : row.id === "inv-1005"
        ? {
            decision: "suppress",
            reason: "All webhook signature checks succeeded; no human escalation required.",
            cited_evidence_ids: [],
            decided_at: offsetIso(10),
            latency_seconds: 10,
            target_team: "payments-oncall",
            feedback: null,
          }
        : {
            decision: "escalate",
            reason: "Price staleness exceeded 3x SLA threshold immediately following deploy #4182.",
            cited_evidence_ids: row.evidence.slice(0, 2).map((e) => e.id),
            decided_at: offsetIso(21),
            latency_seconds: 21,
            target_team: "orders-oncall",
            feedback: null,
          };

  const timeline: TimelineEntry[] = ([
    {
      id: `tl-start-${row.id}`,
      timestamp: row.created_at,
      kind: "event" as const,
      title: row.alert_id ? `Alert ${labels.rule_id} triggered investigation` : "Investigation started",
      detail: `Namespace ${labels.namespace} · cluster ${labels.cluster} · mode ${depth_mode}`,
      source: row.source,
      status: "started",
    },
    ...row.evidence.map((ev) => ({
      id: `tl-${ev.id}`,
      timestamp: ev.observed_at,
      kind: "evidence" as const,
      title: ev.summary,
      detail: ev.query,
      source: ev.source,
      ref_id: ev.id,
    })),
    ...action_proposals.map((prop) => ({
      id: `tl-${prop.id}`,
      timestamp: offsetIso(65),
      kind: "action" as const,
      title: prop.title,
      detail: prop.exact_change,
      source: prop.connection,
      status: prop.status,
      ref_id: prop.id,
    })),
  ] as TimelineEntry[]).sort((a, b) => Date.parse(a.timestamp) - Date.parse(b.timestamp));

  const created: InvestigationExtras = {
    severity,
    depth_mode,
    confidence,
    alert_labels: labels,
    skills: row.service === "payment-webhook" ? ["webhook-signature-audit"] : ["lgtm-rca", "k8s-pod-triage"],
    reference_time: null,
    timezone: "UTC",
    tracked_issue: null,
    parent_investigation_id: null,
    parent_id: null,
    reinvestigation_of: null,
    triage,
    escalation,
    agents,
    timeline,
    action_proposals,
    followups: [],
    steers: [],
    my_feedback_note: null,
  };
  state.extras.set(row.id, created);
  return created;
}

function enrichCitation(cit: Citation): EnrichedCitation {
  const startMs = Date.parse(cit.range_start) || Date.now() - 60 * 60_000;
  const endMs = Date.parse(cit.range_end) || Date.now();
  const stepMs = Math.max(60_000, Math.floor((endMs - startMs) / 11));

  if (cit.source === "prometheus") {
    const values = [4, 5, 6, 8, 12, 16, 21, 27, 33, 39, 44, 47];
    return {
      ...cit,
      service: "orders-sync",
      unit: "min",
      threshold: 15,
      external_url: `http://localhost:3000/explore?left=%5B%22now-1h%22,%22now%22,%22Prometheus%22%5D&query=${encodeURIComponent(cit.query)}`,
      series: values.map((value, idx) => ({
        timestamp: new Date(startMs + idx * stepMs).toISOString(),
        value,
      })),
    };
  }

  return {
    ...cit,
    service: "orders-sync",
    external_url: `http://localhost:3000/explore?left=%5B%22now-1h%22,%22now%22,%22Loki%22%5D&query=${encodeURIComponent(cit.query)}`,
    log_lines: [
      {
        timestamp: new Date(startMs + stepMs * 2).toISOString(),
        level: "INFO",
        pod: "orders-sync-7c9f8b-k4x2p",
        message: 'deploy_hook="post-start" supplier="northwind" action="rebuild_price_cache" status="starting"',
      },
      {
        timestamp: new Date(startMs + stepMs * 3).toISOString(),
        level: "WARN",
        pod: "orders-sync-7c9f8b-k4x2p",
        message: 'price_cache lock_key="prices:northwind:lock" held_by="old-replica-9d2a" retrying=1/3',
      },
      {
        timestamp: new Date(startMs + stepMs * 4).toISOString(),
        level: "ERROR",
        pod: "orders-sync-7c9f8b-k4x2p",
        message: 'price cache rebuild failed supplier="northwind" err="redis lock timeout after 15000ms" deploy_sha="a8f31c9"',
      },
      {
        timestamp: new Date(startMs + stepMs * 6).toISOString(),
        level: "WARN",
        pod: "orders-sync-7c9f8b-k4x2p",
        message: 'serving stale price cache supplier="northwind" age_minutes=32 sla_limit=15',
      },
      {
        timestamp: new Date(startMs + stepMs * 10).toISOString(),
        level: "ERROR",
        pod: "orders-sync-7c9f8b-k4x2p",
        message: 'alert StalePrices firing supplier="northwind" age_minutes=47',
      },
    ],
  };
}

function enrichReport(row: InvestigationDetail): InvestigationDetail["report"] {
  if (!row.report) return null;
  if (row.id !== "inv-1006") return row.report;
  const enrichedMarkdown =
    row.report.markdown.trimEnd() +
    "\n\n### Supplier cache comparison\n\n" +
    "| Supplier | Cache age | SLA limit | Status |\n" +
    "| --- | --- | --- | --- |\n" +
    "| northwind | 47m | 15m | Breached |\n" +
    "| contoso | 4m | 15m | Healthy |\n" +
    "| fabrikam | 6m | 15m | Healthy |\n\n" +
    "```chart\n" +
    "title: Price age (minutes) — northwind\n" +
    "unit: min\n" +
    "threshold: 15\n" +
    "points: 4, 6, 9, 14, 19, 26, 34, 41, 47\n" +
    "```\n";
  return {
    ...row.report,
    markdown: enrichedMarkdown,
  };
}

/** The visibility rule of M04-10. */
function visible(me: Account, row: Investigation): boolean {
  return (
    me.permissions.includes("investigations.read_all") ||
    row.started_by?.id === me.id ||
    row.source === "worker" ||
    db.views.has(`${me.id}:${row.id}`)
  );
}

function findVisible(me: Account, id: string | undefined): InvestigationDetail {
  const row = find(db.investigations, id, "investigation");
  if (!visible(me, row)) throw notFound("investigation");
  return row;
}

function toListItem(row: InvestigationDetail): EnrichedInvestigation {
  const { theories: _theories, evidence: _evidence, report: _report, my_feedback: _feedback, ...item } = row;
  const extras = ensureExtras(row);
  return {
    ...item,
    severity: extras.severity,
    depth_mode: extras.depth_mode,
    confidence: extras.confidence,
    alert_labels: extras.alert_labels,
    skills: extras.skills,
    reference_time: extras.reference_time,
    timezone: extras.timezone,
    tracked_issue: extras.tracked_issue,
    parent_investigation_id: extras.parent_investigation_id,
    parent_id: extras.parent_id,
    reinvestigation_of: extras.reinvestigation_of,
  };
}

function toDetailItem(row: InvestigationDetail): EnrichedInvestigationDetail {
  const extras = ensureExtras(row);
  const report = enrichReport(row);
  const citation_previews: Record<string, CitationPreview> = {};
  for (const ref of report?.citations ?? []) {
    const cit = db.citations.find((c) => c.id === ref.id);
    if (cit) {
      const enriched = enrichCitation(cit);
      citation_previews[cit.id] = {
        id: enriched.id,
        source: enriched.source,
        summary: enriched.summary,
        query: enriched.query,
        range_start: enriched.range_start,
        range_end: enriched.range_end,
        external_url: enriched.external_url,
        series: enriched.series,
        unit: enriched.unit,
        threshold: enriched.threshold,
        log_lines: enriched.log_lines,
      };
    }
  }
  return {
    ...row,
    report,
    severity: extras.severity,
    depth_mode: extras.depth_mode,
    confidence: extras.confidence,
    alert_labels: extras.alert_labels,
    skills: extras.skills,
    reference_time: extras.reference_time,
    timezone: extras.timezone,
    tracked_issue: extras.tracked_issue,
    parent_investigation_id: extras.parent_investigation_id,
    parent_id: extras.parent_id,
    reinvestigation_of: extras.reinvestigation_of,
    triage: extras.triage,
    escalation: extras.escalation,
    agents: extras.agents,
    timeline: extras.timeline,
    action_proposals: extras.action_proposals,
    followups: extras.followups,
    steers: extras.steers,
    my_feedback_note: extras.my_feedback_note,
    citation_previews,
  };
}

function enrichAlert(alert: Alert): EnrichedAlert {
  return {
    ...alert,
    labels: defaultAlertLabels(alert.service, alert.id, alert.id),
    triage_status: alert.investigation_id ? "escalated" : alert.state === "resolved" ? "triaged" : "pending",
  };
}

function buildFollowUpAnswer(row: InvestigationDetail, question: string, selectionQuote?: string | null): string {
  const lower = question.toLowerCase();
  if (lower.includes("other supplier") || lower.includes("stale")) {
    return "Checked Prometheus `price_age_seconds` across all suppliers: only **northwind** breached the 15-minute SLA (47m). `contoso` (4m) and `fabrikam` (6m) stayed healthy.";
  }
  if (lower.includes("deploy") || lower.includes("sha") || lower.includes("commit")) {
    return "Deploy `#4182` (`a8f31c9`) rolled out 49 minutes before the alert. Its post-start hook timed out waiting on Redis lock `prices:northwind:lock` held by the terminating pod.";
  }
  if (selectionQuote) {
    return `Regarding "${selectionQuote.slice(0, 80)}": corroborated across ${row.evidence.length || 2} telemetry queries in \`${row.service ?? "orders-sync"}\`. No secondary regression was observed outside this fault window.`;
  }
  return `Based on the ${row.evidence.length} collected evidence items for \`${row.service ?? "the service"}\`, the primary fault signal remains isolated to ${row.title.toLowerCase()} with no cascading errors in adjacent namespaces.`;
}

export function startMockInvestigation(
  me: Account,
  title: string,
  source: InvestigationSource,
  extra: Partial<InvestigationDetail> = {},
  parityExtra: Partial<Pick<InvestigationExtras, "depth_mode" | "skills" | "reference_time" | "timezone" | "parent_investigation_id" | "parent_id" | "reinvestigation_of">> = {},
): EnrichedInvestigation {
  const row: InvestigationDetail = {
    id: nextId("inv"),
    title,
    service: null,
    status: "queued",
    source,
    started_by: person(me),
    alert_id: null,
    created_at: new Date().toISOString(),
    closed_at: null,
    theories: [],
    evidence: [],
    report: null,
    my_feedback: null,
    ...extra,
  };
  db.investigations.unshift(row);
  const extras = ensureExtras(row);
  if (parityExtra.depth_mode) extras.depth_mode = parityExtra.depth_mode;
  if (parityExtra.skills) extras.skills = parityExtra.skills;
  if (parityExtra.reference_time !== undefined) extras.reference_time = parityExtra.reference_time;
  if (parityExtra.timezone !== undefined) extras.timezone = parityExtra.timezone;
  if (parityExtra.parent_investigation_id !== undefined) {
    extras.parent_investigation_id = parityExtra.parent_investigation_id;
  }
  if (parityExtra.parent_id !== undefined) {
    extras.parent_id = parityExtra.parent_id;
  }
  if (parityExtra.reinvestigation_of !== undefined) {
    extras.reinvestigation_of = parityExtra.reinvestigation_of;
  }
  return toListItem(row);
}

const ISO_TIMESTAMP_RE = /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})/g;

/** A stand-in for the real parser: enough to build the confirm step on. */
function extract(text: string): Extraction {
  const lower = text.toLowerCase();
  const isoMatches = [...text.matchAll(ISO_TIMESTAMP_RE)].map((match) => match[0]);
  const minutes = /last\s+(\d+)\s*(?:min(?:ute)?s?|m\b)/.exec(lower);
  const hours = /last\s+(\d+)\s*(?:hour|hr)s?\b/.exec(lower);

  const now = Date.now();
  let startIso = new Date(now - 60 * 60_000).toISOString();
  let endIso = new Date(now).toISOString();
  let source: Extraction["window"]["source"] = "inferred";

  if (isoMatches.length >= 2) {
    const first = Date.parse(isoMatches[0]!);
    const second = Date.parse(isoMatches[1]!);
    if (!Number.isNaN(first) && !Number.isNaN(second)) {
      startIso = new Date(first).toISOString();
      endIso = new Date(second).toISOString();
      source = "explicit";
    }
  } else if (minutes) {
    startIso = new Date(now - Number(minutes[1]) * 60_000).toISOString();
    source = "explicit";
  } else if (hours) {
    startIso = new Date(now - Number(hours[1]) * 3_600_000).toISOString();
    source = "explicit";
  }

  const service =
    ["orders-sync", "payment-webhook"].find((name) => lower.includes(name)) ??
    /\bservice\s*[:=]\s*([a-z0-9][a-z0-9_-]*)/i.exec(text)?.[1] ??
    null;

  const environment =
    /\b(production|staging)\b/.exec(lower)?.[1] ??
    /\benv(?:ironment)?\s*[:=]\s*([a-z0-9_-]+)/i.exec(text)?.[1]?.toLowerCase() ??
    null;

  const alertName =
    db.alerts.find((alert) => lower.includes(alert.name.toLowerCase()))?.name ??
    /\balert(?:name)?\s*[:=]\s*([A-Za-z0-9_-]+)/i.exec(text)?.[1] ??
    null;

  const quotedErrors = [...text.matchAll(/"([^"]+)"/g)].map((match) => match[1]!);
  const errorLine =
    quotedErrors.length === 0 ? /\berror\s*:\s*([^\n]+)/i.exec(text)?.[1]?.trim() : undefined;

  return {
    service,
    environment,
    alert_name: alertName,
    error_strings: errorLine ? [errorLine] : quotedErrors,
    window: {
      start: startIso,
      end: endIso,
      source,
    },
  };
}

export const handlers = [
  route("get", BASE, {}, ({ me, query }) => {
    if (query.get("scope") === "all" && !me.permissions.includes("investigations.read_all")) {
      throw new ApiError(403, "permission_denied", "Only an organization admin can list every investigation.");
    }
    const mine = (row: Investigation) =>
      row.started_by?.id === me.id || db.views.has(`${me.id}:${row.id}`) || row.source === "worker";
    const rows = db.investigations.filter((row) => (query.get("scope") === "all" ? visible(me, row) : mine(row)));
    const decision = query.get("decision");
    return paged(rows.filter((row) => !decision || (row.decision ?? "none") === decision).map(toListItem), query, 20);
  }),
  route("post", BASE, { ...RUN, status: 201 }, async ({ me, body }) => {
    const input = await body<ParityStartInvestigation>();
    const window = input.extraction?.window;
    if (window) {
      const startMs = Date.parse(window.start);
      const endMs = Date.parse(window.end);
      if (Number.isNaN(startMs) || Number.isNaN(endMs)) {
        throw invalid("Enter valid ISO timestamps for the time window.", 422);
      }
      if (endMs < startMs) {
        throw invalid("The time window ends before it starts.", 422);
      }
    }
    const parityExtra = {
      depth_mode: input.depth_mode,
      skills: input.skills,
      reference_time: input.reference_time,
      timezone: input.timezone,
    };
    if (input.alert_id) {
      const alert = find(db.alerts, input.alert_id, "alert");
      const started = startMockInvestigation(
        me,
        alert.name,
        "manual",
        { service: alert.service, alert_id: alert.id },
        parityExtra,
      );
      alert.investigation_id = started.id;
      return started;
    }
    if (!input.question?.trim()) throw invalid("Write a question or choose an alert.");
    return startMockInvestigation(
      me,
      input.question.trim(),
      "manual",
      { service: input.extraction?.service ?? null },
      parityExtra,
    );
  }),
  route("post", `${BASE}/extract`, RUN, async ({ body }) => {
    const { text } = await body<{ text: string }>();
    if (!text?.trim()) throw invalid("Write a question or paste an incident.");
    return extract(text);
  }),
  route("get", `${BASE}/:id`, {}, ({ me, params }) => {
    const row = findVisible(me, params.id);
    db.views.add(`${me.id}:${row.id}`);
    return toDetailItem(row);
  }),
  route("get", `${BASE}/:id/milestones`, {}, ({ me, params }) => {
    const row = ensureExtras(findVisible(me, params.id));
    return { parent_id: row.parent_id ?? null, reinvestigation_of: row.reinvestigation_of ?? null };
  }),
  route("post", `${BASE}/:id/steer`, { ...RUN, status: 202 }, async ({ me, params, body }) => {
    const row = findVisible(me, params.id);
    if (row.status !== "running") {
      throw new ApiError(409, "conflict", "No turn is running, so there is nothing to steer.");
    }
    const payload = await body<{ message?: string }>().catch(() => ({ message: "" }));
    const message = payload.message?.trim() ?? "";
    const extras = ensureExtras(row);
    const nowIso = new Date().toISOString();
    const steer: SteerItem = {
      id: nextId("steer"),
      message,
      status: "applied",
      created_at: nowIso,
      applied_at: nowIso,
    };
    if (message) {
      extras.steers.push(steer);
      extras.timeline.push({
        id: `tl-${steer.id}`,
        timestamp: nowIso,
        kind: "steer",
        title: "Steer guidance applied to running turn",
        detail: message,
        source: me.email,
        status: "applied",
      });
    }
    return { queued: true, steer };
  }),
  route("post", `${BASE}/:id/messages`, { ...RUN, status: 202 }, ({ me, params }) => {
    findVisible(me, params.id);
    return { queued: true };
  }),
  route("post", `${BASE}/:id/followups`, { ...RUN, status: 201 }, async ({ me, params, body }) => {
    const row = findVisible(me, params.id);
    const payload = await body<{
      question: string;
      asked_by?: string;
      selection_quote?: string | null;
      mentions?: string[];
    }>();
    const question = payload.question?.trim();
    if (!question) throw invalid("Write a follow-up question.");
    const extras = ensureExtras(row);
    const mentions =
      payload.mentions && payload.mentions.length > 0
        ? payload.mentions
        : [...question.matchAll(/@([a-zA-Z0-9._-]+)/g)].map((m) => m[1]!);
    const item: FollowUpItem = {
      id: nextId("fu"),
      question,
      answer: buildFollowUpAnswer(row, question, payload.selection_quote),
      asked_by: payload.asked_by?.trim() || me.email,
      mentions,
      selection_quote: payload.selection_quote ?? null,
      created_at: new Date().toISOString(),
    };
    extras.followups.push(item);
    return item;
  }),
  route("post", `${BASE}/:id/actions/:proposalId`, RUN, async ({ me, params, body }) => {
    const row = findVisible(me, params.id);
    const extras = ensureExtras(row);
    const proposal = extras.action_proposals.find((p) => p.id === params.proposalId);
    if (!proposal) throw notFound("action proposal");
    const { decision } = await body<{ decision: "approve" | "reject" | "always_allow" }>();
    if (!["approve", "reject", "always_allow"].includes(decision)) {
      throw invalid("Unknown action decision.");
    }
    const nowIso = new Date().toISOString();
    proposal.status = decision === "approve" ? "approved" : decision === "reject" ? "rejected" : "always_allowed";
    proposal.decided_by = me.email;
    proposal.decided_at = nowIso;
    const tl = extras.timeline.find((entry) => entry.ref_id === proposal.id);
    if (tl) tl.status = proposal.status;
    return proposal;
  }),
  route("post", `${BASE}/:id/triage/continue`, RUN, ({ me, params }) => {
    const row = findVisible(me, params.id);
    const extras = ensureExtras(row);
    extras.triage = { ...extras.triage, continued: true };
    const started = startMockInvestigation(
      me,
      `${row.title} (deep follow-up)`,
      "manual",
      { service: row.service, alert_id: row.alert_id, status: "running" },
      { depth_mode: "default", parent_investigation_id: row.id },
    );
    return { triage: extras.triage, investigation: started };
  }),
  route("post", `${BASE}/:id/escalation/feedback`, RUN, async ({ me, params, body }) => {
    const row = findVisible(me, params.id);
    const extras = ensureExtras(row);
    const { value } = await body<{ value: "helpful" | "noisy" }>();
    if (value !== "helpful" && value !== "noisy") throw invalid("Unknown escalation feedback.");
    extras.escalation = { ...extras.escalation, feedback: value };
    return extras.escalation;
  }),
  route("post", `${BASE}/:id/issue`, { ...RUN, status: 201 }, ({ me, params }) => {
    const row = findVisible(me, params.id);
    const extras = ensureExtras(row);
    if (!extras.tracked_issue) {
      const created = createIssueFromInvestigation({
        investigationId: row.id,
        title: row.title,
        service: row.service ?? "orders-sync",
        severity: extras.severity,
        status: row.status,
        owner: me.email,
      });
      extras.tracked_issue = {
        id: created.id,
        key: created.key,
        url: `/issues/${created.id}`,
        title: created.title,
        created_at: created.created_at,
      };
    }
    return extras.tracked_issue;
  }),
  route("post", `${BASE}/:id/issue/unlink`, RUN, ({ me, params }) => {
    const row = findVisible(me, params.id);
    const extras = ensureExtras(row);
    if (extras.tracked_issue) {
      unlinkInvestigationFromIssue(row.id, extras.tracked_issue.id);
      extras.tracked_issue = null;
    }
    return { unlinked: true };
  }),
  route("post", `${BASE}/:id/postmortem`, RUN, ({ me, params }) => {
    const row = findVisible(me, params.id);
    const extras = ensureExtras(row);
    const evidenceBullets =
      row.evidence.length > 0
        ? row.evidence.map((ev) => `- **${ev.source}** (${ev.id}): ${ev.summary} (\`${ev.query}\`)`).join("\n")
        : "- Telemetry captured in investigation evidence trail.";
    const draft: PostmortemDraft = {
      title: `Postmortem: ${row.title}`,
      severity: extras.severity,
      generated_at: new Date().toISOString(),
      markdown: [
        `# Postmortem: ${row.title}`,
        "",
        `- **Service:** ${row.service ?? "orders-sync"}`,
        `- **Severity:** ${extras.severity.toUpperCase()}`,
        `- **Confidence:** ${extras.confidence}%`,
        `- **Started:** ${row.created_at}`,
        `- **Closed:** ${row.closed_at ?? "In progress"}`,
        "",
        "## Summary & Root Cause",
        row.report?.markdown.split("\n\n")[1] ??
          `Automated investigation traced ${row.title.toLowerCase()} to a stalled remediation hook in ${row.service ?? "orders-sync"}.`,
        "",
        "## Key Evidence",
        evidenceBullets,
        "",
        "## Action Items",
        "- [ ] Add automated post-deploy readiness check for cache warmup and consumer heartbeats.",
        "- [ ] Configure alert routing rule with runbook link and owner annotation.",
        "- [ ] Review retry backoff and distributed lock TTL in deployment manifests.",
      ].join("\n"),
    };
    return draft;
  }),
  route("post", `${BASE}/:id/reinvestigate`, { ...RUN, status: 201 }, ({ me, params }) => {
    const row = findVisible(me, params.id);
    return startMockInvestigation(
      me,
      row.title,
      "manual",
      {
        service: row.service,
        alert_id: row.alert_id,
        theories: row.theories.map((t) => ({ ...t })),
        evidence: row.evidence.map((e) => ({ ...e })),
        report: row.report ? { ...row.report, citations: [...row.report.citations] } : null,
      },
      { parent_investigation_id: row.id, parent_id: row.id, reinvestigation_of: row.id },
    );
  }),
  route("post", `${BASE}/:id/feedback`, RUN, async ({ me, params, body }) => {
    const row = findVisible(me, params.id);
    const { value, comment } = await body<{ value: "up" | "down"; comment?: string }>();
    row.my_feedback = value;
    const extras = ensureExtras(row);
    if (comment !== undefined) {
      extras.my_feedback_note = comment.trim() || null;
    }
    return { value, comment: extras.my_feedback_note };
  }),
  route("get", "/api/v1/citations/:id", {}, ({ me, params }) => {
    const citation = find(db.citations, params.id, "citation");
    findVisible(me, citation.investigation_id);
    return enrichCitation(citation);
  }),
  route("get", "/api/v1/alerts", {}, () => all(db.alerts.map(enrichAlert))),
];
