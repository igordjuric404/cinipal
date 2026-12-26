import { useQuery } from "@tanstack/react-query";
import { useMemo, useRef, useState } from "react";
import { Link, Outlet, useSearchParams } from "react-router";
import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  type AnalyticsDrilldownItem,
  type AnalyticsOriginKey,
  type AnalyticsRangePreset,
  type AnalyticsRankedRow,
  getAnalyticsOverview,
  getAnalyticsSummary,
} from "./api";
import { ActivityHeatmap, BurndownChart, TrendChart } from "./charts";
import { exportAnalyticsCsv, exportAnalyticsPng } from "./export";
import { AnalyticsFeedbackPage } from "./FeedbackPage";
import { AnalyticsSessionsPage } from "./SessionsListPage";
import "./analytics.css";

const RANGE_PRESETS: { value: AnalyticsRangePreset; label: string }[] = [
  { value: "7d", label: "7d" },
  { value: "30d", label: "30d" },
  { value: "90d", label: "90d" },
  { value: "custom", label: "Custom" },
];

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;
const ORIGIN_KEYS: AnalyticsOriginKey[] = ["slack", "web", "api", "mcp"];

type DrilldownFilter =
  | { kind: "origin"; value: AnalyticsDrilldownItem["origin"]; label: string }
  | { kind: "service"; value: string; label: string }
  | { kind: "team"; value: string; label: string }
  | { kind: "date"; value: string; label: string }
  | { kind: "day"; value: number; label: string };

function parseRange(raw: string | null): AnalyticsRangePreset {
  if (raw === "7d" || raw === "30d" || raw === "90d" || raw === "custom") return raw;
  return "30d";
}

function toApiWindow(range: AnalyticsRangePreset, customFrom: string, customTo: string): string {
  if (range !== "custom") return range;
  const start = customFrom <= customTo ? customFrom : customTo;
  const end = customFrom <= customTo ? customTo : customFrom;
  return `${start}T00:00:00Z/${end}T23:59:59Z`;
}

function formatDelta(current: number, previous: number, isFloat = false): { text: string; positive: boolean } {
  const diff = current - previous;
  const rounded = isFloat ? Number(diff.toFixed(2)) : Math.round(diff);
  if (rounded === 0) return { text: "0 vs prev", positive: true };
  if (previous === 0) return { text: `+${isFloat ? rounded.toFixed(2) : rounded}`, positive: rounded > 0 };
  const pct = Math.round((diff / previous) * 100);
  const sign = pct > 0 ? "+" : "";
  return { text: `${sign}${pct}%`, positive: diff >= 0 };
}

function sessionsHref(metric: string, apiWindow: string, period: "current" | "previous" = "current"): string {
  const params = new URLSearchParams({ metric, window: apiWindow });
  if (period === "previous") params.set("period", "previous");
  return `/analytics/sessions?${params.toString()}`;
}

function RankedTable({
  id,
  title,
  subtitle,
  entityLabel,
  metricPrefix,
  currentRows,
  previousRows,
  apiWindow,
  comparePrevious,
}: {
  id: string;
  title: string;
  subtitle: string;
  entityLabel: string;
  metricPrefix: "user" | "channel" | "investigator";
  currentRows: AnalyticsRankedRow[];
  previousRows: AnalyticsRankedRow[];
  apiWindow: string;
  comparePrevious: boolean;
}) {
  const prevById = useMemo(() => new Map(previousRows.map((row) => [row.id, row.sessions])), [previousRows]);

  return (
    <section className="analytics-panel" aria-labelledby={id}>
      <div className="analytics-panel-head">
        <div>
          <h2 id={id}>{title}</h2>
          <p className="muted analytics-panel-sub">{subtitle}</p>
        </div>
      </div>
      {currentRows.length === 0 ? (
        <EmptyState title={`No ${title.toLowerCase()} in this window`}>
          Sessions matching this ranking will appear here once recorded.
        </EmptyState>
      ) : (
        <div className="analytics-table-wrap">
          <table className="analytics-table" aria-label={title}>
            <thead>
              <tr>
                <th scope="col">{entityLabel}</th>
                <th scope="col" className="analytics-num">
                  Sessions
                </th>
                {comparePrevious && (
                  <>
                    <th scope="col" className="analytics-num">
                      Previous
                    </th>
                    <th scope="col" className="analytics-num">
                      Delta
                    </th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {currentRows.map((row) => {
                const prev = prevById.get(row.id) ?? 0;
                const diff = row.sessions - prev;
                const diffText = diff > 0 ? `+${diff}` : String(diff);
                return (
                  <tr key={row.id}>
                    <td>
                      <Link
                        to={sessionsHref(`${metricPrefix}:${row.id}`, apiWindow)}
                        className="analytics-inv-link"
                      >
                        {metricPrefix === "channel" ? <code>{row.name}</code> : row.name}
                      </Link>
                    </td>
                    <td className="analytics-num">{row.sessions.toLocaleString("en-US")}</td>
                    {comparePrevious && (
                      <>
                        <td className="analytics-num muted">{prev.toLocaleString("en-US")}</td>
                        <td className="analytics-num">
                          <span
                            className={`analytics-delta-pill ${
                              diff >= 0 ? "analytics-delta-positive" : "analytics-delta-negative"
                            }`}
                          >
                            {diffText}
                          </span>
                        </td>
                      </>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function AnalyticsDashboard() {
  const [searchParams, setSearchParams] = useSearchParams();
  const range = parseRange(searchParams.get("range"));
  const customFrom = searchParams.get("from") ?? "2026-12-11";
  const customTo = searchParams.get("to") ?? "2026-12-25";
  const apiWindow = toApiWindow(range, customFrom, customTo);

  const [comparePrevious, setComparePrevious] = useState(false);
  const [drilldown, setDrilldown] = useState<DrilldownFilter | null>(null);
  const [exportStatus, setExportStatus] = useState<string | null>(null);
  const trendSvgRef = useRef<SVGSVGElement | null>(null);

  const summaryQuery = useQuery({
    queryKey: ["analytics", "summary", apiWindow],
    queryFn: () => getAnalyticsSummary({ window: apiWindow }),
  });

  const overviewQuery = useQuery({
    queryKey: [
      "analytics",
      "overview",
      range,
      range === "custom" ? customFrom : "",
      range === "custom" ? customTo : "",
    ],
    queryFn: () =>
      getAnalyticsOverview({
        range,
        from: range === "custom" ? customFrom : undefined,
        to: range === "custom" ? customTo : undefined,
      }),
    retry: false,
  });

  const setRange = (nextRange: AnalyticsRangePreset) => {
    const next = new URLSearchParams(searchParams);
    next.set("range", nextRange);
    if (nextRange === "custom") {
      if (!next.get("from")) next.set("from", customFrom);
      if (!next.get("to")) next.set("to", customTo);
    } else {
      next.delete("from");
      next.delete("to");
    }
    setSearchParams(next, { replace: true });
    setDrilldown(null);
  };

  const setCustomDate = (key: "from" | "to", value: string) => {
    const next = new URLSearchParams(searchParams);
    next.set("range", "custom");
    next.set(key, value);
    setSearchParams(next, { replace: true });
  };

  const drilldownMatches = useMemo(() => {
    const items = overviewQuery.data?.drilldown_items ?? [];
    if (!drilldown) return items;
    switch (drilldown.kind) {
      case "origin":
        return items.filter((item) => item.origin === drilldown.value);
      case "service":
        return items.filter((item) => item.service === drilldown.value);
      case "team":
        return items.filter((item) => item.team === drilldown.value);
      case "date":
        return items.filter((item) => item.date === drilldown.value);
      case "day":
        return items.filter((item) => item.day === drilldown.value);
    }
  }, [overviewQuery.data?.drilldown_items, drilldown]);

  const handleExportCsv = () => {
    if (!overviewQuery.data) return;
    const filename = exportAnalyticsCsv(overviewQuery.data);
    setExportStatus(`Exported ${filename}`);
  };

  const handleExportPng = async () => {
    if (!overviewQuery.data) return;
    const filename = await exportAnalyticsPng(overviewQuery.data, trendSvgRef.current);
    setExportStatus(`Exported ${filename}`);
  };

  const summary = summaryQuery.data;
  const overview = overviewQuery.data;

  const summaryTiles = summary
    ? [
        {
          id: "sessions",
          label: "Sessions",
          value: summary.metrics.sessions.current.toLocaleString("en-US"),
          previous: summary.metrics.sessions.previous.toLocaleString("en-US"),
          delta: formatDelta(summary.metrics.sessions.current, summary.metrics.sessions.previous),
          href: sessionsHref("sessions", apiWindow),
        },
        {
          id: "active_users",
          label: "Active users",
          value: summary.metrics.active_users.current.toLocaleString("en-US"),
          previous: summary.metrics.active_users.previous.toLocaleString("en-US"),
          delta: formatDelta(summary.metrics.active_users.current, summary.metrics.active_users.previous),
          href: sessionsHref("active_users", apiWindow),
        },
        {
          id: "sessions_per_user",
          label: "Sessions per user",
          value: summary.metrics.sessions_per_user.current.toFixed(2),
          previous: summary.metrics.sessions_per_user.previous.toFixed(2),
          delta: formatDelta(
            summary.metrics.sessions_per_user.current,
            summary.metrics.sessions_per_user.previous,
            true,
          ),
          href: sessionsHref("sessions_per_user", apiWindow),
        },
        {
          id: "new_users",
          label: "New users",
          value: summary.metrics.new_users.current.toLocaleString("en-US"),
          previous: summary.metrics.new_users.previous.toLocaleString("en-US"),
          delta: formatDelta(summary.metrics.new_users.current, summary.metrics.new_users.previous),
          href: sessionsHref("new_users", apiWindow),
        },
      ]
    : [];

  return (
    <div className="analytics-page">
      <PageHeader
        title="Analytics"
        actions={
          <div className="analytics-header-actions">
            <div className="analytics-range-group" role="group" aria-label="Date range">
              {RANGE_PRESETS.map((preset) => (
                <button
                  key={preset.value}
                  type="button"
                  className="analytics-range-btn"
                  aria-pressed={range === preset.value}
                  onClick={() => setRange(preset.value)}
                >
                  {preset.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              className="button analytics-compare-btn"
              aria-pressed={comparePrevious}
              onClick={() => setComparePrevious((prev) => !prev)}
            >
              Compare previous period
            </button>
            <button
              type="button"
              className="button"
              onClick={handleExportCsv}
              disabled={!overview}
            >
              Export CSV
            </button>
            <button
              type="button"
              className="button"
              onClick={() => void handleExportPng()}
              disabled={!overview}
            >
              Export PNG
            </button>
          </div>
        }
      />

      {range === "custom" && (
        <div className="analytics-custom-range" role="group" aria-label="Custom date range">
          <label className="analytics-date-field">
            <span>From</span>
            <input
              type="date"
              value={customFrom}
              max={customTo}
              onChange={(event) => setCustomDate("from", event.target.value)}
            />
          </label>
          <label className="analytics-date-field">
            <span>To</span>
            <input
              type="date"
              value={customTo}
              min={customFrom}
              onChange={(event) => setCustomDate("to", event.target.value)}
            />
          </label>
        </div>
      )}

      {exportStatus && (
        <div className="analytics-export-banner" role="status">
          <span>{exportStatus}</span>
          <button type="button" className="button" onClick={() => setExportStatus(null)}>
            Dismiss
          </button>
        </div>
      )}

      {summaryQuery.isPending ? (
        <Loading label="Loading analytics" />
      ) : summaryQuery.isError ? (
        <ErrorNotice error={summaryQuery.error} onRetry={() => void summaryQuery.refetch()} />
      ) : summary ? (
        <>
          <p className="analytics-window-caption muted">
            Window: <strong>{summary.window.start.slice(0, 10)}</strong> to{" "}
            <strong>{summary.window.end.slice(0, 10)}</strong> (UTC). Click any metric tile or ranked row to inspect
            matching sessions.
          </p>

          <section className="analytics-kpi-grid" aria-label="Session and user metrics">
            {summaryTiles.map((tile) => (
              <Link key={tile.id} to={tile.href} className="analytics-kpi-card analytics-kpi-link">
                <span className="analytics-kpi-label">{tile.label}</span>
                <strong className="analytics-kpi-value">{tile.value}</strong>
                <div className="analytics-kpi-delta-row">
                  <span
                    className={`analytics-delta-pill ${
                      tile.delta.positive ? "analytics-delta-positive" : "analytics-delta-negative"
                    }`}
                  >
                    {tile.delta.text}
                  </span>
                  <span className="muted analytics-kpi-compare">
                    {comparePrevious ? `prev: ${tile.previous}` : "View sessions →"}
                  </span>
                </div>
              </Link>
            ))}
          </section>

          <section className="analytics-three-col" aria-label="Top users, channels, and investigators">
            <RankedTable
              id="top-users-heading"
              title="Top users"
              subtitle="Most active human session starters"
              entityLabel="User"
              metricPrefix="user"
              currentRows={summary.metrics.top_users.current}
              previousRows={summary.metrics.top_users.previous}
              apiWindow={apiWindow}
              comparePrevious={comparePrevious}
            />
            <RankedTable
              id="top-channels-heading"
              title="Top channels"
              subtitle="Busiest Slack incident and triage channels"
              entityLabel="Channel"
              metricPrefix="channel"
              currentRows={summary.metrics.top_channels.current}
              previousRows={summary.metrics.top_channels.previous}
              apiWindow={apiWindow}
              comparePrevious={comparePrevious}
            />
            <RankedTable
              id="top-investigators-heading"
              title="Top investigators"
              subtitle="Ranked by started investigations"
              entityLabel="Investigator"
              metricPrefix="investigator"
              currentRows={summary.metrics.top_investigators.current}
              previousRows={summary.metrics.top_investigators.previous}
              apiWindow={apiWindow}
              comparePrevious={comparePrevious}
            />
          </section>

          <section className="analytics-panel" aria-labelledby="sessions-by-origin-heading">
            <div className="analytics-panel-head">
              <div>
                <h2 id="sessions-by-origin-heading">Sessions by origin</h2>
                <p className="muted analytics-panel-sub">
                  Metered session starts across Slack, Web, API, and MCP (click to open sessions list)
                </p>
              </div>
            </div>
            <div className="analytics-origin-grid">
              {ORIGIN_KEYS.map((key) => {
                const cur = summary.metrics.by_origin.current[key] ?? 0;
                const prev = summary.metrics.by_origin.previous[key] ?? 0;
                const delta = formatDelta(cur, prev);
                return (
                  <Link
                    key={key}
                    to={sessionsHref(`origin:${key}`, apiWindow)}
                    className="analytics-origin-card analytics-kpi-link"
                  >
                    <div className="analytics-origin-top">
                      <span className="analytics-origin-name">
                        <i className={`analytics-dot analytics-origin-${key}`} />
                        {key.toUpperCase()}
                      </span>
                      <strong>{cur.toLocaleString("en-US")}</strong>
                    </div>
                    <div className="analytics-origin-meta muted">
                      <span>{delta.text}</span>
                      {comparePrevious && <span>prev: {prev.toLocaleString("en-US")}</span>}
                      <span>Open list →</span>
                    </div>
                  </Link>
                );
              })}
            </div>
          </section>

          {overview && (
            <>
              <section className="analytics-kpi-grid" aria-label="Key performance indicators">
                {overview.kpis.map((kpi) => (
                  <article key={kpi.id} className="analytics-kpi-card">
                    <span className="analytics-kpi-label">{kpi.label}</span>
                    <strong className="analytics-kpi-value">{kpi.value}</strong>
                    <div className="analytics-kpi-delta-row">
                      <span
                        className={`analytics-delta-pill ${
                          kpi.delta_positive ? "analytics-delta-positive" : "analytics-delta-negative"
                        }`}
                      >
                        {kpi.delta}
                      </span>
                      <span className="muted analytics-kpi-compare">{kpi.comparison_label}</span>
                    </div>
                  </article>
                ))}
              </section>

              <div className="analytics-two-col">
                <section className="analytics-panel" aria-labelledby="trend-heading">
                  <div className="analytics-panel-head">
                    <div>
                      <h2 id="trend-heading">Investigations &amp; MTTR trend</h2>
                      <p className="muted analytics-panel-sub">Volume vs. median time to resolution</p>
                    </div>
                  </div>
                  <TrendChart
                    points={overview.trend}
                    selectedDate={drilldown?.kind === "date" ? drilldown.value : null}
                    onSelectDate={(date) =>
                      setDrilldown((prev) =>
                        prev?.kind === "date" && prev.value === date
                          ? null
                          : { kind: "date", value: date, label: `Date: ${date}` },
                      )
                    }
                    svgRef={trendSvgRef}
                  />
                </section>

                <section className="analytics-panel" aria-labelledby="heatmap-heading">
                  <div className="analytics-panel-head">
                    <div>
                      <h2 id="heatmap-heading">7×24 activity heatmap</h2>
                      <p className="muted analytics-panel-sub">Incident triage intensity by weekday &amp; UTC hour</p>
                    </div>
                  </div>
                  <ActivityHeatmap
                    cells={overview.heatmap}
                    selectedDay={drilldown?.kind === "day" ? drilldown.value : null}
                    onSelectDay={(day, hour) =>
                      setDrilldown((prev) =>
                        prev?.kind === "day" && prev.value === day
                          ? null
                          : {
                              kind: "day",
                              value: day,
                              label: `Weekday: ${DAY_NAMES[day]} (${String(hour).padStart(2, "0")}:00 UTC)`,
                            },
                      )
                    }
                  />
                </section>
              </div>

              <section className="analytics-panel" aria-labelledby="origin-heading">
                <div className="analytics-panel-head">
                  <div>
                    <h2 id="origin-heading">Origin breakdown</h2>
                    <p className="muted analytics-panel-sub">Where investigations start across Alert, Slack, Web, and API</p>
                  </div>
                </div>
                <div className="analytics-origin-bar" aria-hidden="true">
                  {overview.origins.map((origin) => (
                    <div
                      key={origin.origin}
                      className={`analytics-origin-seg analytics-origin-${origin.origin.toLowerCase()}`}
                      style={{ width: `${origin.share_pct}%` }}
                      title={`${origin.origin}: ${origin.share_pct}%`}
                    />
                  ))}
                </div>
                <div className="analytics-origin-grid">
                  {overview.origins.map((origin) => {
                    const isActive = drilldown?.kind === "origin" && drilldown.value === origin.origin;
                    return (
                      <button
                        key={origin.origin}
                        type="button"
                        className={`analytics-origin-card ${isActive ? "is-selected" : ""}`}
                        aria-pressed={isActive}
                        onClick={() =>
                          setDrilldown(
                            isActive
                              ? null
                              : { kind: "origin", value: origin.origin, label: `Origin: ${origin.origin}` },
                          )
                        }
                      >
                        <div className="analytics-origin-top">
                          <span className="analytics-origin-name">
                            <i className={`analytics-dot analytics-origin-${origin.origin.toLowerCase()}`} />
                            {origin.origin}
                          </span>
                          <strong>{origin.share_pct}%</strong>
                        </div>
                        <div className="analytics-origin-meta muted">
                          <span>{origin.count} runs</span>
                          <span>{origin.avg_mttr_minutes}m MTTR</span>
                          <span>{origin.auto_resolved_pct}% auto</span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </section>

              <div className="analytics-two-col">
                <section className="analytics-panel" aria-labelledby="service-adoption-heading">
                  <div className="analytics-panel-head">
                    <div>
                      <h2 id="service-adoption-heading">Service adoption</h2>
                      <p className="muted analytics-panel-sub">Top services by investigation volume and automation rate</p>
                    </div>
                  </div>
                  <div className="analytics-table-wrap">
                    <table className="analytics-table">
                      <thead>
                        <tr>
                          <th scope="col">Service</th>
                          <th scope="col" className="analytics-num">Runs</th>
                          <th scope="col" className="analytics-num">Auto-resolved</th>
                          <th scope="col" className="analytics-num">MTTR</th>
                        </tr>
                      </thead>
                      <tbody>
                        {overview.services.map((svc) => {
                          const isActive = drilldown?.kind === "service" && drilldown.value === svc.service;
                          return (
                            <tr
                              key={svc.service}
                              className={`analytics-clickable-row ${isActive ? "is-selected" : ""}`}
                              onClick={() =>
                                setDrilldown(
                                  isActive
                                    ? null
                                    : { kind: "service", value: svc.service, label: `Service: ${svc.service}` },
                                )
                              }
                            >
                              <td>
                                <button type="button" className="analytics-row-btn">
                                  <code>{svc.service}</code>
                                </button>
                              </td>
                              <td className="analytics-num">{svc.investigations}</td>
                              <td className="analytics-num">{svc.auto_resolved_pct}%</td>
                              <td className="analytics-num">{svc.mttr_minutes}m</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </section>

                <section className="analytics-panel" aria-labelledby="team-adoption-heading">
                  <div className="analytics-panel-head">
                    <div>
                      <h2 id="team-adoption-heading">Team adoption</h2>
                      <p className="muted analytics-panel-sub">Active engineers and Slack workflow adoption by team</p>
                    </div>
                  </div>
                  <div className="analytics-table-wrap">
                    <table className="analytics-table">
                      <thead>
                        <tr>
                          <th scope="col">Team</th>
                          <th scope="col" className="analytics-num">Active</th>
                          <th scope="col" className="analytics-num">Runs</th>
                          <th scope="col" className="analytics-num">Slack %</th>
                        </tr>
                      </thead>
                      <tbody>
                        {overview.teams.map((team) => {
                          const isActive = drilldown?.kind === "team" && drilldown.value === team.team;
                          return (
                            <tr
                              key={team.team}
                              className={`analytics-clickable-row ${isActive ? "is-selected" : ""}`}
                              onClick={() =>
                                setDrilldown(
                                  isActive
                                    ? null
                                    : { kind: "team", value: team.team, label: `Team: ${team.team}` },
                                )
                              }
                            >
                              <td>
                                <button type="button" className="analytics-row-btn">
                                  {team.team}
                                </button>
                              </td>
                              <td className="analytics-num">
                                {team.active_users}/{team.total_users}
                              </td>
                              <td className="analytics-num">{team.investigations}</td>
                              <td className="analytics-num">{team.slack_adoption_pct}%</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </section>
              </div>

              <section className="analytics-panel analytics-drilldown-panel" aria-labelledby="drilldown-heading">
                <div className="analytics-panel-head">
                  <div>
                    <h2 id="drilldown-heading">
                      Drill-down investigations {drilldown ? `· ${drilldown.label}` : "· All highlights"}
                    </h2>
                    <p className="muted analytics-panel-sub">
                      {drilldown
                        ? `Filtered by ${drilldown.label}. Select another chart slice or clear to view all.`
                        : "Click any origin card, service, team, trend bar, or heatmap day above to filter."}
                    </p>
                  </div>
                  {drilldown && (
                    <button type="button" className="button" onClick={() => setDrilldown(null)}>
                      Clear drill-down
                    </button>
                  )}
                </div>

                {drilldownMatches.length === 0 ? (
                  <EmptyState title="No matching sample investigations">
                    No highlighted investigations matched {drilldown?.label}. Try another slice or clear the filter.
                  </EmptyState>
                ) : (
                  <div className="analytics-table-wrap">
                    <table className="analytics-table">
                      <thead>
                        <tr>
                          <th scope="col">Investigation</th>
                          <th scope="col">Service</th>
                          <th scope="col">Origin</th>
                          <th scope="col" className="analytics-num">MTTR</th>
                          <th scope="col">Resolution</th>
                          <th scope="col">Feedback</th>
                        </tr>
                      </thead>
                      <tbody>
                        {drilldownMatches.map((item) => (
                          <tr key={item.id}>
                            <td>
                              <Link to={`/investigations/${item.id}`} className="analytics-inv-link">
                                {item.title}
                              </Link>
                            </td>
                            <td>
                              <code>{item.service}</code>
                            </td>
                            <td>{item.origin}</td>
                            <td className="analytics-num">{item.mttr_minutes}m</td>
                            <td>
                              <span
                                className={`analytics-pill ${
                                  item.auto_resolved ? "analytics-pill-ok" : "analytics-pill-muted"
                                }`}
                              >
                                {item.auto_resolved ? "Auto-resolved" : "Manual assist"}
                              </span>
                            </td>
                            <td>
                              {item.feedback === "up" ? (
                                <span className="analytics-pill analytics-pill-ok">Thumbs up</span>
                              ) : item.feedback === "down" ? (
                                <span className="analytics-pill analytics-pill-warn">Thumbs down</span>
                              ) : (
                                <span className="muted">Unrated</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              <div className="analytics-two-col">
                <section className="analytics-panel" aria-labelledby="feedback-heading">
                  <div className="analytics-panel-head">
                    <div>
                      <h2 id="feedback-heading">Feedback analytics</h2>
                      <p className="muted analytics-panel-sub">
                        Operator thumbs up/down accuracy and top notes.{" "}
                        <Link to="/analytics/feedback">Open the feedback list</Link>
                      </p>
                    </div>
                    <span className="analytics-delta-pill analytics-delta-positive">
                      {overview.feedback.accuracy_pct}% positive ({overview.feedback.delta_pct})
                    </span>
                  </div>

                  <div className="analytics-feedback-summary">
                    <div className="analytics-feedback-stat">
                      <span className="muted">Thumbs up</span>
                      <strong>{overview.feedback.thumbs_up}</strong>
                    </div>
                    <div className="analytics-feedback-stat">
                      <span className="muted">Thumbs down</span>
                      <strong>{overview.feedback.thumbs_down}</strong>
                    </div>
                    <div className="analytics-feedback-stat">
                      <span className="muted">Unrated</span>
                      <strong>{overview.feedback.unrated}</strong>
                    </div>
                  </div>

                  <div className="analytics-feedback-bar" aria-hidden="true">
                    <div
                      className="analytics-feedback-bar-up"
                      style={{ width: `${overview.feedback.accuracy_pct}%` }}
                    />
                  </div>

                  <ul className="analytics-notes-list">
                    {overview.feedback.top_notes.map((note) => (
                      <li key={note.id} className="analytics-note-item">
                        <div className="analytics-note-head">
                          <span
                            className={`analytics-pill ${
                              note.sentiment === "up" ? "analytics-pill-ok" : "analytics-pill-warn"
                            }`}
                          >
                            {note.sentiment === "up" ? "Thumbs up" : "Thumbs down"}
                          </span>
                          <code>{note.service}</code>
                          <span className="muted analytics-note-author">{note.author}</span>
                        </div>
                        <p>{note.note}</p>
                      </li>
                    ))}
                  </ul>
                </section>

                <section className="analytics-panel" aria-labelledby="usage-burndown-heading">
                  <div className="analytics-panel-head">
                    <div>
                      <h2 id="usage-burndown-heading">Usage breakdown &amp; monthly burndown</h2>
                      <p className="muted analytics-panel-sub">
                        {overview.usage.used_credits.toLocaleString("en-US")} /{" "}
                        {overview.usage.monthly_allowance_credits.toLocaleString("en-US")} credits used ·{" "}
                        {overview.usage.days_remaining} days left
                      </p>
                    </div>
                    <div className="analytics-header-actions">
                      <Link to="/usage" className="button">
                        Usage page
                      </Link>
                      <Link to="/settings/usage" className="button">
                        Usage settings
                      </Link>
                    </div>
                  </div>

                  <BurndownChart
                    points={overview.usage.burndown}
                    allowance={overview.usage.monthly_allowance_credits}
                  />

                  <ul className="analytics-usage-cats">
                    {overview.usage.categories.map((cat) => (
                      <li key={cat.category} className="analytics-usage-cat">
                        <div className="analytics-usage-cat-head">
                          <span>{cat.category}</span>
                          <span className="muted">
                            {cat.credits.toLocaleString("en-US")} credits ({cat.share_pct}%)
                          </span>
                        </div>
                        <div className="analytics-usage-track">
                          <div className="analytics-usage-fill" style={{ width: `${cat.share_pct}%` }} />
                        </div>
                      </li>
                    ))}
                  </ul>
                </section>
              </div>
            </>
          )}
        </>
      ) : null}
    </div>
  );
}

export const page: PageModule = {
  title: "Analytics",
  path: "analytics",
  navOrder: 35,
  permission: "analytics.read",
  element: <Outlet />,
  children: [
    { index: true, element: <AnalyticsDashboard /> },
    { path: "sessions", element: <AnalyticsSessionsPage /> },
    { path: "feedback", element: <AnalyticsFeedbackPage /> },
  ],
};
