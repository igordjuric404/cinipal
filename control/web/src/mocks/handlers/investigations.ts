import { ApiError } from "../../api/client";
import type {
  Extraction,
  Investigation,
  InvestigationDetail,
  InvestigationSource,
  StartInvestigation,
} from "../../api/investigations";
import { type Account, person } from "../accounts";
import { db, nextId } from "../db";
import { all, find, invalid, notFound, paged, route } from "../http";

const BASE = "/api/v1/investigations";
const RUN = { permission: "investigations.run" } as const;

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

function toListItem(row: InvestigationDetail): Investigation {
  const { theories: _theories, evidence: _evidence, report: _report, my_feedback: _feedback, ...item } = row;
  return item;
}

export function startMockInvestigation(
  me: Account,
  title: string,
  source: InvestigationSource,
  extra: Partial<InvestigationDetail> = {},
): Investigation {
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
  return toListItem(row);
}

/** A stand-in for the real parser: enough to build the confirm step on. */
function extract(text: string): Extraction {
  const lower = text.toLowerCase();
  const minutes = /last (\d+) min/.exec(lower);
  const end = Date.now();
  const start = end - Number(minutes?.[1] ?? 60) * 60_000;
  return {
    service: ["orders-sync", "payment-webhook"].find((name) => lower.includes(name)) ?? null,
    environment: /\b(production|staging)\b/.exec(lower)?.[1] ?? null,
    alert_name: db.alerts.find((alert) => lower.includes(alert.name.toLowerCase()))?.name ?? null,
    error_strings: [...text.matchAll(/"([^"]+)"/g)].map((match) => match[1]!),
    window: {
      start: new Date(start).toISOString(),
      end: new Date(end).toISOString(),
      source: minutes ? "explicit" : "inferred",
    },
  };
}

export const handlers = [
  route("get", BASE, {}, ({ me, query }) => {
    if (query.get("scope") === "all" && !me.permissions.includes("investigations.read_all")) {
      throw new ApiError(403, "permission_denied", "Only an organization admin can list every investigation.");
    }
    const mine = (row: Investigation) => row.started_by?.id === me.id || db.views.has(`${me.id}:${row.id}`) || row.source === "worker";
    const rows = db.investigations.filter((row) => (query.get("scope") === "all" ? visible(me, row) : mine(row)));
    return paged(rows.map(toListItem), query, 20);
  }),
  route("post", BASE, { ...RUN, status: 201 }, async ({ me, body }) => {
    const input = await body<StartInvestigation>();
    const window = input.extraction?.window;
    if (window && window.end < window.start) throw invalid("The time window ends before it starts.", 422);
    if (input.alert_id) {
      const alert = find(db.alerts, input.alert_id, "alert");
      const started = startMockInvestigation(me, alert.name, "manual", { service: alert.service, alert_id: alert.id });
      alert.investigation_id = started.id;
      return started;
    }
    if (!input.question?.trim()) throw invalid("Write a question or choose an alert.");
    return startMockInvestigation(me, input.question.trim(), "manual", { service: input.extraction?.service ?? null });
  }),
  route("post", `${BASE}/extract`, RUN, async ({ body }) => {
    const { text } = await body<{ text: string }>();
    if (!text?.trim()) throw invalid("Write a question or paste an incident.");
    return extract(text);
  }),
  route("get", `${BASE}/:id`, {}, ({ me, params }) => {
    const row = findVisible(me, params.id);
    db.views.add(`${me.id}:${row.id}`);
    return row;
  }),
  route("post", `${BASE}/:id/steer`, { ...RUN, status: 202 }, ({ me, params }) => {
    if (findVisible(me, params.id).status !== "running") {
      throw new ApiError(409, "conflict", "No turn is running, so there is nothing to steer.");
    }
    return { queued: true };
  }),
  route("post", `${BASE}/:id/messages`, { ...RUN, status: 202 }, ({ me, params }) => {
    findVisible(me, params.id);
    return { queued: true };
  }),
  route("post", `${BASE}/:id/reinvestigate`, { ...RUN, status: 201 }, ({ me, params }) => {
    const row = findVisible(me, params.id);
    return startMockInvestigation(me, row.title, "manual", { service: row.service, alert_id: row.alert_id });
  }),
  route("post", `${BASE}/:id/feedback`, RUN, async ({ me, params, body }) => {
    const row = findVisible(me, params.id);
    const { value } = await body<{ value: "up" | "down" }>();
    row.my_feedback = value;
    return { value };
  }),
  route("get", "/api/v1/citations/:id", {}, ({ me, params }) => {
    const citation = find(db.citations, params.id, "citation");
    findVisible(me, citation.investigation_id);
    return citation;
  }),
  route("get", "/api/v1/alerts", {}, () => all(db.alerts)),
];
