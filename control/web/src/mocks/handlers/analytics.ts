import type {
  AnalyticsBurndownPoint,
  AnalyticsDrilldownItem,
  AnalyticsHeatmapCell,
  AnalyticsOriginKey,
  AnalyticsOverview,
  AnalyticsRangePreset,
  AnalyticsRankedRow,
  AnalyticsSessionItem,
  AnalyticsSessionsResponse,
  AnalyticsSummary,
  AnalyticsTrendPoint,
} from "../../pages/analytics/api";
import { ACCOUNTS, ORG_ID } from "../accounts";
import { invalid, route } from "../http";

const RANGE_CONFIG: Record<
  AnalyticsRangePreset,
  {
    days: number;
    scale: number;
    mttrMin: number;
    mttrDelta: string;
    invCount: number;
    invDelta: string;
    autoPct: number;
    autoDelta: string;
    accPct: number;
    accDelta: string;
  }
> = {
  "7d": {
    days: 7,
    scale: 1,
    mttrMin: 12.4,
    mttrDelta: "-24%",
    invCount: 64,
    invDelta: "+14%",
    autoPct: 68.8,
    autoDelta: "+6.2pp",
    accPct: 93.1,
    accDelta: "+2.4pp",
  },
  "30d": {
    days: 30,
    scale: 3.4,
    mttrMin: 14.3,
    mttrDelta: "-28%",
    invCount: 218,
    invDelta: "+19%",
    autoPct: 64.2,
    autoDelta: "+8.4pp",
    accPct: 91.8,
    accDelta: "+3.1pp",
  },
  "90d": {
    days: 90,
    scale: 9.2,
    mttrMin: 16.8,
    mttrDelta: "-35%",
    invCount: 612,
    invDelta: "+41%",
    autoPct: 59.5,
    autoDelta: "+12.7pp",
    accPct: 89.4,
    accDelta: "+5.0pp",
  },
  custom: {
    days: 14,
    scale: 1.9,
    mttrMin: 13.6,
    mttrDelta: "-19%",
    invCount: 126,
    invDelta: "+11%",
    autoPct: 66.0,
    autoDelta: "+4.9pp",
    accPct: 92.2,
    accDelta: "+1.8pp",
  },
};

function formatMttr(minutes: number): string {
  const mins = Math.floor(minutes);
  const secs = Math.round((minutes - mins) * 60);
  return `${mins}m ${String(secs).padStart(2, "0")}s`;
}

function isoDateOffset(base: Date, offsetDays: number): string {
  const d = new Date(base.getTime() + offsetDays * 86_400_000);
  return d.toISOString().slice(0, 10);
}

function shortDateLabel(iso: string): string {
  const d = new Date(`${iso}T00:00:00Z`);
  return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" }).format(d);
}

function parseIsoDate(iso: string, fallback: Date): Date {
  const parsed = new Date(`${iso}T00:00:00Z`);
  return Number.isNaN(parsed.getTime()) ? fallback : parsed;
}

function buildTrend(
  range: AnalyticsRangePreset,
  fromIso: string,
  endIso: string,
  baseMttr: number,
  pointCount: number,
): AnalyticsTrendPoint[] {
  const start = new Date(`${fromIso}T00:00:00Z`);
  const end = new Date(`${endIso}T00:00:00Z`);
  const spanDays = Math.max(0, Math.round((end.getTime() - start.getTime()) / 86_400_000));
  const actualCount = range === "custom" ? Math.min(14, spanDays + 1) : pointCount;
  const stepDays = range === "90d" ? 6 : range === "30d" ? 2 : 1;
  const points: AnalyticsTrendPoint[] = [];

  for (let idx = 0; idx < actualCount; idx += 1) {
    let date: string;
    if (range === "custom") {
      const offset = actualCount <= 1 ? 0 : Math.round((idx / (actualCount - 1)) * spanDays);
      date = isoDateOffset(start, offset);
    } else {
      const rev = actualCount - 1 - idx;
      date = isoDateOffset(end, -rev * stepDays);
    }
    const wave = Math.sin((idx + 1) * 0.7) * 3 + Math.cos((idx + 1) * 0.35) * 2;
    const investigations = Math.max(4, Math.round((range === "90d" ? 36 : range === "30d" ? 14 : 9) + wave));
    const auto_resolved = Math.min(investigations, Math.max(2, Math.round(investigations * (0.6 + ((idx % 4) * 0.04)))));
    const mttr_minutes = Number(
      Math.max(6.5, baseMttr + ((actualCount / 2 - idx) * 0.35) + Math.sin(idx) * 1.4).toFixed(1),
    );
    points.push({
      date,
      label: shortDateLabel(date),
      investigations,
      auto_resolved,
      mttr_minutes,
    });
  }
  return points;
}

function buildHeatmap(scale: number): AnalyticsHeatmapCell[] {
  const cells: AnalyticsHeatmapCell[] = [];
  for (let day = 0; day < 7; day += 1) {
    const isWeekend = day >= 5;
    for (let hour = 0; hour < 24; hour += 1) {
      const workPeak = hour >= 8 && hour <= 18 ? 3.2 : hour >= 19 && hour <= 22 ? 1.5 : 0.6;
      const deploySpike = (day === 1 || day === 3) && (hour === 10 || hour === 15) ? 2.4 : 0;
      const base = (isWeekend ? 0.5 : 1.0) * workPeak + deploySpike;
      const jitter = ((day * 7 + hour * 13) % 5) * 0.35;
      const count = Math.max(0, Math.round((base + jitter) * Math.sqrt(scale)));
      cells.push({ day, hour, count });
    }
  }
  return cells;
}

function buildBurndown(usedCredits: number, allowance: number): AnalyticsBurndownPoint[] {
  const points: AnalyticsBurndownPoint[] = [];
  const totalDays = 30;
  const currentDay = 21;
  for (let day = 1; day <= totalDays; day += 3) {
    const ideal = Math.max(0, Math.round(allowance * (1 - day / totalDays)));
    if (day <= currentDay) {
      const progress = day / currentDay;
      const spent = Math.round(usedCredits * Math.pow(progress, 0.92));
      points.push({
        day,
        label: `Day ${day}`,
        remaining_credits: Math.max(0, allowance - spent),
        ideal_credits: ideal,
        projected_credits: day === currentDay ? Math.max(0, allowance - spent) : null,
      });
    } else {
      const dailyBurn = usedCredits / currentDay;
      const projectedRemaining = Math.max(0, Math.round(allowance - dailyBurn * day));
      points.push({
        day,
        label: `Day ${day}`,
        remaining_credits: Math.max(0, allowance - usedCredits),
        ideal_credits: ideal,
        projected_credits: projectedRemaining,
      });
    }
  }
  return points;
}

function buildOverview(range: AnalyticsRangePreset, customFrom?: string, customTo?: string): AnalyticsOverview {
  const baseCfg = RANGE_CONFIG[range];
  const today = new Date("2026-12-25T12:00:00Z");
  const defaultTo = today.toISOString().slice(0, 10);
  const defaultFrom = isoDateOffset(new Date(`${defaultTo}T00:00:00Z`), -(baseCfg.days - 1));

  let from = range === "custom" && customFrom ? customFrom : defaultFrom;
  let to = range === "custom" && customTo ? customTo : defaultTo;

  const startDate = parseIsoDate(from, new Date(`${defaultFrom}T00:00:00Z`));
  const endDate = parseIsoDate(to, new Date(`${defaultTo}T00:00:00Z`));
  if (startDate.getTime() > endDate.getTime()) {
    from = endDate.toISOString().slice(0, 10);
    to = startDate.toISOString().slice(0, 10);
  } else {
    from = startDate.toISOString().slice(0, 10);
    to = endDate.toISOString().slice(0, 10);
  }

  let cfg = baseCfg;
  if (range === "custom") {
    const customDays = Math.max(
      1,
      Math.round((new Date(`${to}T00:00:00Z`).getTime() - new Date(`${from}T00:00:00Z`).getTime()) / 86_400_000) + 1,
    );
    const ratio = customDays / 14;
    const dayShift = (customDays % 7) * 0.2;
    const invCount = Math.max(6, Math.round(customDays * 8.4 + (customDays % 5)));
    const mttrMin = Number(Math.max(8.2, Math.min(22.5, 11.4 + Math.min(customDays, 45) * 0.14 + dayShift)).toFixed(1));
    const autoPct = Number(Math.max(48.0, Math.min(82.0, 71.5 - Math.min(customDays, 45) * 0.35)).toFixed(1));
    const accPct = Number(Math.max(84.0, Math.min(97.5, 94.8 - Math.min(customDays, 45) * 0.16)).toFixed(1));
    cfg = {
      ...baseCfg,
      days: customDays,
      scale: Number(Math.max(0.5, baseCfg.scale * ratio).toFixed(2)),
      invCount,
      mttrMin,
      autoPct,
      accPct,
    };
  }

  const pointCount = range === "7d" ? 7 : range === "30d" ? 15 : range === "90d" ? 15 : Math.min(14, cfg.days);
  const trend = buildTrend(range, from, to, cfg.mttrMin, pointCount);
  const heatmap = buildHeatmap(cfg.scale);

  const alertCount = Math.round(cfg.invCount * 0.46);
  const slackCount = Math.round(cfg.invCount * 0.28);
  const webCount = Math.round(cfg.invCount * 0.16);
  const apiCount = Math.max(1, cfg.invCount - alertCount - slackCount - webCount);

  const origins = [
    {
      origin: "Alert" as const,
      count: alertCount,
      share_pct: Math.round((alertCount / cfg.invCount) * 100),
      avg_mttr_minutes: Number((cfg.mttrMin * 0.85).toFixed(1)),
      auto_resolved_pct: Math.min(95, Math.round(cfg.autoPct + 9)),
    },
    {
      origin: "Slack" as const,
      count: slackCount,
      share_pct: Math.round((slackCount / cfg.invCount) * 100),
      avg_mttr_minutes: Number((cfg.mttrMin * 1.05).toFixed(1)),
      auto_resolved_pct: Math.round(cfg.autoPct - 4),
    },
    {
      origin: "Web" as const,
      count: webCount,
      share_pct: Math.round((webCount / cfg.invCount) * 100),
      avg_mttr_minutes: Number((cfg.mttrMin * 1.2).toFixed(1)),
      auto_resolved_pct: Math.round(cfg.autoPct - 11),
    },
    {
      origin: "API" as const,
      count: apiCount,
      share_pct: Math.max(1, 100 - Math.round((alertCount / cfg.invCount) * 100) - Math.round((slackCount / cfg.invCount) * 100) - Math.round((webCount / cfg.invCount) * 100)),
      avg_mttr_minutes: Number((cfg.mttrMin * 0.78).toFixed(1)),
      auto_resolved_pct: Math.min(96, Math.round(cfg.autoPct + 14)),
    },
  ];

  const services = [
    {
      service: "orders-sync",
      investigations: Math.round(cfg.invCount * 0.34),
      auto_resolved_pct: Math.min(94, Math.round(cfg.autoPct + 8)),
      mttr_minutes: Number((cfg.mttrMin * 0.82).toFixed(1)),
      trend_delta: "-31% MTTR",
    },
    {
      service: "payment-webhook",
      investigations: Math.round(cfg.invCount * 0.24),
      auto_resolved_pct: Math.round(cfg.autoPct + 3),
      mttr_minutes: Number((cfg.mttrMin * 0.94).toFixed(1)),
      trend_delta: "-22% MTTR",
    },
    {
      service: "checkout-api",
      investigations: Math.round(cfg.invCount * 0.18),
      auto_resolved_pct: Math.round(cfg.autoPct - 7),
      mttr_minutes: Number((cfg.mttrMin * 1.18).toFixed(1)),
      trend_delta: "-14% MTTR",
    },
    {
      service: "inventory-cache",
      investigations: Math.round(cfg.invCount * 0.14),
      auto_resolved_pct: Math.round(cfg.autoPct + 5),
      mttr_minutes: Number((cfg.mttrMin * 0.9).toFixed(1)),
      trend_delta: "-26% MTTR",
    },
    {
      service: "auth-gateway",
      investigations: Math.max(4, Math.round(cfg.invCount * 0.1)),
      auto_resolved_pct: Math.round(cfg.autoPct - 12),
      mttr_minutes: Number((cfg.mttrMin * 1.32).toFixed(1)),
      trend_delta: "-9% MTTR",
    },
  ];

  const teams = [
    {
      team: "Core Commerce",
      active_users: 14,
      total_users: 16,
      investigations: Math.round(cfg.invCount * 0.33),
      slack_adoption_pct: 92,
    },
    {
      team: "Payments SRE",
      active_users: 9,
      total_users: 10,
      investigations: Math.round(cfg.invCount * 0.26),
      slack_adoption_pct: 96,
    },
    {
      team: "Platform Infra",
      active_users: 11,
      total_users: 12,
      investigations: Math.round(cfg.invCount * 0.21),
      slack_adoption_pct: 88,
    },
    {
      team: "Checkout",
      active_users: 7,
      total_users: 9,
      investigations: Math.round(cfg.invCount * 0.12),
      slack_adoption_pct: 79,
    },
    {
      team: "Identity",
      active_users: 5,
      total_users: 8,
      investigations: Math.max(4, Math.round(cfg.invCount * 0.08)),
      slack_adoption_pct: 68,
    },
  ];

  const lastDate = trend.at(-1)?.date ?? to;
  const prevDate = trend.at(-2)?.date ?? to;
  const midDate = trend[Math.floor(trend.length / 2)]?.date ?? from;

  const drilldown_items: AnalyticsDrilldownItem[] = [
    {
      id: "inv-1007",
      title: "Order queue backlog keeps growing",
      service: "orders-sync",
      team: "Core Commerce",
      origin: "Alert",
      date: lastDate,
      day: 3,
      mttr_minutes: 9.4,
      auto_resolved: true,
      feedback: "up",
      status: "running",
    },
    {
      id: "inv-1006",
      title: "Stale prices for supplier northwind",
      service: "orders-sync",
      team: "Core Commerce",
      origin: "Alert",
      date: lastDate,
      day: 1,
      mttr_minutes: 7.2,
      auto_resolved: true,
      feedback: "up",
      status: "completed",
    },
    {
      id: "inv-1005",
      title: "Weekly check of payment callbacks",
      service: "payment-webhook",
      team: "Payments SRE",
      origin: "API",
      date: prevDate,
      day: 2,
      mttr_minutes: 6.1,
      auto_resolved: true,
      feedback: "up",
      status: "completed",
    },
    {
      id: "inv-1004",
      title: "Why did checkout slow down on Tuesday?",
      service: "checkout-api",
      team: "Checkout",
      origin: "Web",
      date: prevDate,
      day: 1,
      mttr_minutes: 18.5,
      auto_resolved: false,
      feedback: "down",
      status: "failed",
    },
    {
      id: "inv-1003",
      title: "Redis evictions spike on inventory-cache",
      service: "inventory-cache",
      team: "Platform Infra",
      origin: "Slack",
      date: midDate,
      day: 4,
      mttr_minutes: 11.8,
      auto_resolved: true,
      feedback: "up",
      status: "completed",
    },
    {
      id: "inv-1002",
      title: "Payment webhook signature mismatch after key rotation",
      service: "payment-webhook",
      team: "Payments SRE",
      origin: "Alert",
      date: midDate,
      day: 3,
      mttr_minutes: 8.6,
      auto_resolved: true,
      feedback: "up",
      status: "completed",
    },
    {
      id: "inv-1001",
      title: "OIDC token refresh latency burst in auth-gateway",
      service: "auth-gateway",
      team: "Identity",
      origin: "Slack",
      date: trend[0]?.date ?? from,
      day: 0,
      mttr_minutes: 19.2,
      auto_resolved: false,
      feedback: "up",
      status: "completed",
    },
    {
      id: "inv-1000",
      title: "Checkout 502 spike during regional failover drill",
      service: "checkout-api",
      team: "Checkout",
      origin: "Web",
      date: trend[0]?.date ?? from,
      day: 5,
      mttr_minutes: 15.4,
      auto_resolved: false,
      feedback: "down",
      status: "completed",
    },
  ];

  const ratedTotal = Math.round(cfg.invCount * 0.72);
  const thumbsUp = Math.round((ratedTotal * cfg.accPct) / 100);
  const thumbsDown = Math.max(2, ratedTotal - thumbsUp);
  const unrated = Math.max(0, cfg.invCount - ratedTotal);

  const monthlyAllowance = 25000;
  const usedCredits = 16420;
  const projectedEndCredits = 23450;

  return {
    range,
    from,
    to,
    kpis: [
      {
        id: "mttr",
        label: "Median MTTR",
        value: formatMttr(cfg.mttrMin),
        raw_value: cfg.mttrMin,
        delta: cfg.mttrDelta,
        delta_positive: true,
        comparison_label: "vs previous period",
      },
      {
        id: "investigations",
        label: "Investigations",
        value: cfg.invCount.toLocaleString("en-US"),
        raw_value: cfg.invCount,
        delta: cfg.invDelta,
        delta_positive: true,
        comparison_label: "vs previous period",
      },
      {
        id: "auto_resolved",
        label: "Auto-resolved",
        value: `${cfg.autoPct.toFixed(1)}%`,
        raw_value: cfg.autoPct,
        delta: cfg.autoDelta,
        delta_positive: true,
        comparison_label: "vs previous period",
      },
      {
        id: "feedback_accuracy",
        label: "Feedback accuracy",
        value: `${cfg.accPct.toFixed(1)}%`,
        raw_value: cfg.accPct,
        delta: cfg.accDelta,
        delta_positive: true,
        comparison_label: "thumbs up rate",
      },
    ],
    trend,
    heatmap,
    origins,
    services,
    teams,
    drilldown_items,
    feedback: {
      thumbs_up: thumbsUp,
      thumbs_down: thumbsDown,
      unrated,
      accuracy_pct: cfg.accPct,
      delta_pct: cfg.accDelta,
      top_notes: [
        {
          id: "fb-1",
          sentiment: "up",
          service: "orders-sync",
          note: "Pinpointed the unbuilt price cache in 40 seconds and linked the exact deploy SHA.",
          author: "admin@cinipal.test",
          created_at: "2026-12-24T14:20:00Z",
        },
        {
          id: "fb-2",
          sentiment: "up",
          service: "payment-webhook",
          note: "Correlated signing-key rotation window with 401 callbacks without noisy hypotheses.",
          author: "member@cinipal.test",
          created_at: "2026-12-23T09:15:00Z",
        },
        {
          id: "fb-3",
          sentiment: "down",
          service: "checkout-api",
          note: "Missed downstream DB connection pool saturation until manually steered to Prometheus pool metrics.",
          author: "other@cinipal.test",
          created_at: "2026-12-22T18:40:00Z",
        },
        {
          id: "fb-4",
          sentiment: "up",
          service: "inventory-cache",
          note: "Proposed safe TTL adjustment with clear rollback command and verified recovery.",
          author: "admin@cinipal.test",
          created_at: "2026-12-21T11:05:00Z",
        },
      ],
    },
    usage: {
      monthly_allowance_credits: monthlyAllowance,
      used_credits: usedCredits,
      projected_end_credits: projectedEndCredits,
      days_remaining: 9,
      categories: [
        { category: "Alert investigations", credits: 7840, tokens_k: 4920, share_pct: 48 },
        { category: "Interactive chat & triage", credits: 4620, tokens_k: 2890, share_pct: 28 },
        { category: "Scheduled workers", credits: 2610, tokens_k: 1640, share_pct: 16 },
        { category: "Action executions & verify", credits: 1350, tokens_k: 820, share_pct: 8 },
      ],
      burndown: buildBurndown(usedCredits, monthlyAllowance),
    },
  };
}

const VALID_RANGES: AnalyticsRangePreset[] = ["7d", "30d", "90d", "custom"];
const ORIGINS: AnalyticsOriginKey[] = ["slack", "web", "api", "mcp"];
const MOCK_NOW_MS = new Date("2026-12-25T18:00:00Z").getTime();

interface MockSessionRow {
  id: string;
  investigation_name: string;
  starter_id: string | null;
  user: string | null;
  started_at_ms: number;
  origin: AnalyticsOriginKey;
  slack_channel_id: string | null;
}

function buildMockSessions(): MockSessionRow[] {
  const dayMs = 86_400_000;
  const users: Array<{ id: string | null; email: string | null }> = [
    { id: ACCOUNTS.admin.id, email: ACCOUNTS.admin.email },
    { id: ACCOUNTS.member.id, email: ACCOUNTS.member.email },
    { id: ACCOUNTS.other.id, email: ACCOUNTS.other.email },
    { id: "user-margaret", email: "margaret@example.test" },
    { id: null, email: null }, // alert-triggered (no human starter)
  ];
  const channels = ["#orders-sync-alerts", "#incidents", "#payments-oncall", "#sre-questions"];
  const titles = [
    "Stale prices for supplier northwind",
    "Order queue backlog keeps growing",
    "Payment webhook 401 signing key mismatch",
    "Inventory cache eviction spike",
    "Checkout API connection pool exhaustion",
    "Orders sync consumer lag recovery",
  ];

  const rows: MockSessionRow[] = [];
  // Deterministic synthetic sessions spanning 180 days so 7d/30d/90d and their previous windows all have rich data.
  for (let i = 0; i < 96; i += 1) {
    const daysAgo = i < 16 ? 0.3 + i * 0.4 : i < 42 ? 7.2 + (i - 16) * 0.85 : 30.5 + (i - 42) * 2.6;
    const started_at_ms = MOCK_NOW_MS - Math.round(daysAgo * dayMs);
    // Keep user-margaret as a "new user" in the last 7d window (only appears when daysAgo < 6).
    const uIdx =
      daysAgo < 6 && i % 5 === 3
        ? 3
        : i % 5 === 4
          ? 4
          : i % 3;
    const actor = users[uIdx]!;
    const origin = actor.id === null ? "slack" : ORIGINS[i % ORIGINS.length]!;
    const channel = origin === "slack" ? channels[i % channels.length]! : null;
    rows.push({
      id: i < 4 ? `inv-100${7 - i}` : `inv-m12-${String(i + 1).padStart(3, "0")}`,
      investigation_name: titles[i % titles.length]!,
      starter_id: actor.id,
      user: actor.email,
      started_at_ms,
      origin,
      slack_channel_id: channel,
    });
  }
  return rows;
}

const MOCK_SESSIONS = buildMockSessions();

function parseMockWindow(raw: string | null): { start: number; end: number } {
  const value = (raw ?? "7d").trim();
  if (value.includes("/")) {
    const [a, b] = value.split("/", 2);
    const start = Date.parse(a ?? "");
    const end = Date.parse(b ?? "");
    if (Number.isNaN(start) || Number.isNaN(end) || start >= end) {
      throw invalid(`invalid window range: ${value}`);
    }
    return { start, end };
  }
  const match = /^(\d+)d?$/i.exec(value);
  if (!match) throw invalid(`invalid window: ${value}`);
  const days = Number(match[1]);
  if (days < 1 || days > 365) throw invalid(`window days must be between 1 and 365, got ${days}`);
  return { start: MOCK_NOW_MS - days * 86_400_000, end: MOCK_NOW_MS };
}

function inWindow(rows: MockSessionRow[], start: number, end: number): MockSessionRow[] {
  return rows.filter((r) => r.started_at_ms >= start && r.started_at_ms < end);
}

function newUserIds(rows: MockSessionRow[], start: number, end: number): Set<string> {
  const firstSeen = new Map<string, number>();
  for (const r of rows) {
    if (!r.starter_id) continue;
    const prev = firstSeen.get(r.starter_id);
    if (prev === undefined || r.started_at_ms < prev) firstSeen.set(r.starter_id, r.started_at_ms);
  }
  const out = new Set<string>();
  for (const [uid, ts] of firstSeen.entries()) {
    if (ts >= start && ts < end) out.add(uid);
  }
  return out;
}

function rankBy(
  rows: MockSessionRow[],
  keyFn: (row: MockSessionRow) => { id: string; name: string } | null,
  limit: number,
): AnalyticsRankedRow[] {
  const map = new Map<string, AnalyticsRankedRow>();
  for (const row of rows) {
    const item = keyFn(row);
    if (!item) continue;
    const existing = map.get(item.id);
    if (existing) existing.sessions += 1;
    else map.set(item.id, { id: item.id, name: item.name, sessions: 1 });
  }
  return Array.from(map.values())
    .sort((a, b) => b.sessions - a.sessions || a.name.localeCompare(b.name))
    .slice(0, limit);
}

function countByOrigin(rows: MockSessionRow[]): Record<AnalyticsOriginKey, number> {
  const out: Record<AnalyticsOriginKey, number> = { slack: 0, web: 0, api: 0, mcp: 0 };
  for (const r of rows) out[r.origin] += 1;
  return out;
}

function computeSummaryWindow(rows: MockSessionRow[], start: number, end: number, topLimit: number) {
  const cur = inWindow(rows, start, end);
  const userRows = cur.filter((r) => r.starter_id !== null);
  const activeUsers = new Set(userRows.map((r) => r.starter_id!)).size;
  const spu = activeUsers === 0 ? 0 : Number((userRows.length / activeUsers).toFixed(4));
  const rankedUsers = rankBy(
    cur,
    (r) => (r.starter_id ? { id: r.starter_id, name: r.user ?? r.starter_id } : null),
    topLimit,
  );
  const rankedChannels = rankBy(
    cur,
    (r) => (r.slack_channel_id ? { id: r.slack_channel_id, name: r.slack_channel_id } : null),
    topLimit,
  );
  return {
    sessions: cur.length,
    active_users: activeUsers,
    sessions_per_user: spu,
    new_users: newUserIds(rows, start, end).size,
    by_origin: countByOrigin(cur),
    top_users: rankedUsers,
    top_channels: rankedChannels,
    top_investigators: rankedUsers,
  };
}

function buildSummary(windowParam: string | null, topLimit: number): AnalyticsSummary {
  const { start, end } = parseMockWindow(windowParam);
  const delta = end - start;
  const prevStart = start - delta;
  const prevEnd = start;
  const cur = computeSummaryWindow(MOCK_SESSIONS, start, end, topLimit);
  const prev = computeSummaryWindow(MOCK_SESSIONS, prevStart, prevEnd, topLimit);
  return {
    org_id: ORG_ID,
    window: {
      start: new Date(start).toISOString(),
      end: new Date(end).toISOString(),
      previous_start: new Date(prevStart).toISOString(),
      previous_end: new Date(prevEnd).toISOString(),
    },
    metrics: {
      sessions: { current: cur.sessions, previous: prev.sessions },
      active_users: { current: cur.active_users, previous: prev.active_users },
      sessions_per_user: { current: cur.sessions_per_user, previous: prev.sessions_per_user },
      new_users: { current: cur.new_users, previous: prev.new_users },
      by_origin: { current: cur.by_origin, previous: prev.by_origin },
      top_users: { current: cur.top_users, previous: prev.top_users },
      top_channels: { current: cur.top_channels, previous: prev.top_channels },
      top_investigators: { current: cur.top_investigators, previous: prev.top_investigators },
    },
  };
}

function buildSessionsList(query: URLSearchParams): AnalyticsSessionsResponse {
  const metric = (query.get("metric") ?? "sessions").trim() || "sessions";
  const period = (query.get("period") ?? "current") === "previous" ? "previous" : "current";
  const sortRaw = query.get("sort") ?? "-started_at";
  const sort: "-started_at" | "started_at" = sortRaw === "started_at" ? "started_at" : "-started_at";
  const value = query.get("value")?.trim() || null;

  const { start: baseStart, end: baseEnd } = parseMockWindow(query.get("window"));
  const delta = baseEnd - baseStart;
  const start = period === "previous" ? baseStart - delta : baseStart;
  const end = period === "previous" ? baseStart : baseEnd;

  const windowed = inWindow(MOCK_SESSIONS, start, end);
  let filtered = windowed;

  if (metric === "active_users" || metric === "sessions_per_user") {
    filtered = windowed.filter((r) => r.starter_id !== null);
  } else if (metric === "new_users") {
    const ids = newUserIds(MOCK_SESSIONS, start, end);
    filtered = windowed.filter((r) => r.starter_id !== null && ids.has(r.starter_id));
  } else if (metric.startsWith("origin:")) {
    const target = metric.slice("origin:".length).toLowerCase();
    filtered = windowed.filter((r) => r.origin === target);
  } else if (metric === "origin" && value) {
    filtered = windowed.filter((r) => r.origin === value.toLowerCase());
  } else if (metric.startsWith("user:") || metric.startsWith("investigator:")) {
    const target = metric.slice(metric.indexOf(":") + 1);
    filtered = windowed.filter((r) => r.starter_id === target);
  } else if ((metric === "user" || metric === "investigator") && value) {
    filtered = windowed.filter((r) => r.starter_id === value);
  } else if (metric.startsWith("channel:")) {
    const target = metric.slice("channel:".length);
    filtered = windowed.filter((r) => r.slack_channel_id === target);
  } else if (metric === "channel" && value) {
    filtered = windowed.filter((r) => r.slack_channel_id === value);
  }

  const descending = sort === "-started_at";
  const items: AnalyticsSessionItem[] = [...filtered]
    .sort((a, b) => (descending ? b.started_at_ms - a.started_at_ms : a.started_at_ms - b.started_at_ms))
    .map((r) => ({
      id: r.id,
      investigation_name: r.investigation_name,
      user: r.user,
      starter_id: r.starter_id,
      started_at: new Date(r.started_at_ms).toISOString(),
      origin: r.origin,
      slack_channel_id: r.slack_channel_id,
    }));

  return {
    metric,
    period,
    sort,
    window: { start: new Date(start).toISOString(), end: new Date(end).toISOString() },
    total: items.length,
    items,
  };
}

export const handlers = [
  route("get", "/api/v1/analytics/summary", { permission: "analytics.read" }, ({ query }) => {
    const topLimit = Math.min(100, Math.max(1, Number(query.get("top_limit") ?? 10)));
    return buildSummary(query.get("window"), topLimit);
  }),
  route("get", "/admin/analytics/summary", { permission: "analytics.read" }, ({ query }) => {
    const topLimit = Math.min(100, Math.max(1, Number(query.get("top_limit") ?? 10)));
    return buildSummary(query.get("window"), topLimit);
  }),
  route("get", "/api/v1/analytics/sessions", { permission: "analytics.read" }, ({ query }) =>
    buildSessionsList(query),
  ),
  route("get", "/admin/analytics/sessions", { permission: "analytics.read" }, ({ query }) =>
    buildSessionsList(query),
  ),
  route("get", "/api/v1/analytics/feedback", { permission: "analytics.read" }, ({ query }) => {
    const direction = query.get("direction");
    const items = [
      {
        id: "fb-1",
        investigation_id: "inv-1006",
        investigation_href: "/investigations/inv-1006",
        direction: "down" as const,
        description: "Wrong component named as the cause.",
        user_id: "user-grace",
        source: "web",
        created_at: "2026-12-20T12:00:00Z",
        alert_name: "StalePrices",
        investigation_status: "open",
      },
      {
        id: "fb-2",
        investigation_id: "inv-1002",
        investigation_href: "/investigations/inv-1002",
        direction: "up" as const,
        description: null,
        user_id: "user-ada",
        source: "slack_button",
        created_at: "2026-12-19T09:00:00Z",
        alert_name: "PaymentWebhookFailures",
        investigation_status: "closed",
      },
    ].filter((row) => !direction || row.direction === direction);
    return { items, next_cursor: null };
  }),
  route("get", "/api/v1/analytics/overview", { permission: "analytics.read" }, ({ query }) => {
    const rawRange = query.get("range") ?? "30d";
    const range: AnalyticsRangePreset = (VALID_RANGES as string[]).includes(rawRange)
      ? (rawRange as AnalyticsRangePreset)
      : "30d";
    return buildOverview(range, query.get("from") ?? undefined, query.get("to") ?? undefined);
  }),
];
