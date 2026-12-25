import { useQuery } from "@tanstack/react-query";
import { useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import type { PageModule } from "../../app/pages";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  type AnalyticsDrilldownItem,
  type AnalyticsRangePreset,
  getAnalyticsOverview,
} from "./api";
import { ActivityHeatmap, BurndownChart, TrendChart } from "./charts";
import { exportAnalyticsCsv, exportAnalyticsPng } from "./export";
import "./analytics.css";

const RANGE_PRESETS: { value: AnalyticsRangePreset; label: string }[] = [
  { value: "7d", label: "7d" },
  { value: "30d", label: "30d" },
  { value: "90d", label: "90d" },
  { value: "custom", label: "Custom" },
];

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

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

function AnalyticsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const range = parseRange(searchParams.get("range"));
  const customFrom = searchParams.get("from") ?? "2026-12-11";
  const customTo = searchParams.get("to") ?? "2026-12-25";

  const [drilldown, setDrilldown] = useState<DrilldownFilter | null>(null);
  const [exportStatus, setExportStatus] = useState<string | null>(null);
  const trendSvgRef = useRef<SVGSVGElement | null>(null);

  const query = useQuery({
    queryKey: ["analytics", "overview", range, range === "custom" ? customFrom : "", range === "custom" ? customTo : ""],
    queryFn: () =>
      getAnalyticsOverview({
        range,
        from: range === "custom" ? customFrom : undefined,
        to: range === "custom" ? customTo : undefined,
      }),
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
    const items = query.data?.drilldown_items ?? [];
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
  }, [query.data?.drilldown_items, drilldown]);

  const handleExportCsv = () => {
    if (!query.data) return;
    const filename = exportAnalyticsCsv(query.data);
    setExportStatus(`Exported ${filename}`);
  };

  const handleExportPng = async () => {
    if (!query.data) return;
    const filename = await exportAnalyticsPng(query.data, trendSvgRef.current);
    setExportStatus(`Exported ${filename}`);
  };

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
              className="button"
              onClick={handleExportCsv}
              disabled={!query.data}
            >
              Export CSV
            </button>
            <button
              type="button"
              className="button"
              onClick={() => void handleExportPng()}
              disabled={!query.data}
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

      {query.isPending ? (
        <Loading label="Loading analytics" />
      ) : query.isError ? (
        <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <>
          <p className="analytics-window-caption muted">
            Showing synthetic telemetry for <strong>{query.data.from}</strong> to <strong>{query.data.to}</strong>.
            Click any chart point, heatmap day, origin, service, or team row to drill down.
          </p>

          <section className="analytics-kpi-grid" aria-label="Key performance indicators">
            {query.data.kpis.map((kpi) => (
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
                points={query.data.trend}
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
                cells={query.data.heatmap}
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
              {query.data.origins.map((origin) => (
                <div
                  key={origin.origin}
                  className={`analytics-origin-seg analytics-origin-${origin.origin.toLowerCase()}`}
                  style={{ width: `${origin.share_pct}%` }}
                  title={`${origin.origin}: ${origin.share_pct}%`}
                />
              ))}
            </div>
            <div className="analytics-origin-grid">
              {query.data.origins.map((origin) => {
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
                    {query.data.services.map((svc) => {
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
                    {query.data.teams.map((team) => {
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
                          <span className={`analytics-pill ${item.auto_resolved ? "analytics-pill-ok" : "analytics-pill-muted"}`}>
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
                  <p className="muted analytics-panel-sub">Operator thumbs up/down accuracy and top notes</p>
                </div>
                <span className="analytics-delta-pill analytics-delta-positive">
                  {query.data.feedback.accuracy_pct}% positive ({query.data.feedback.delta_pct})
                </span>
              </div>

              <div className="analytics-feedback-summary">
                <div className="analytics-feedback-stat">
                  <span className="muted">Thumbs up</span>
                  <strong>{query.data.feedback.thumbs_up}</strong>
                </div>
                <div className="analytics-feedback-stat">
                  <span className="muted">Thumbs down</span>
                  <strong>{query.data.feedback.thumbs_down}</strong>
                </div>
                <div className="analytics-feedback-stat">
                  <span className="muted">Unrated</span>
                  <strong>{query.data.feedback.unrated}</strong>
                </div>
              </div>

              <div className="analytics-feedback-bar" aria-hidden="true">
                <div
                  className="analytics-feedback-bar-up"
                  style={{ width: `${query.data.feedback.accuracy_pct}%` }}
                />
              </div>

              <ul className="analytics-notes-list">
                {query.data.feedback.top_notes.map((note) => (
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
                    {query.data.usage.used_credits.toLocaleString("en-US")} /{" "}
                    {query.data.usage.monthly_allowance_credits.toLocaleString("en-US")} credits used ·{" "}
                    {query.data.usage.days_remaining} days left
                  </p>
                </div>
                <Link to="/settings/usage" className="button">
                  Usage settings
                </Link>
              </div>

              <BurndownChart
                points={query.data.usage.burndown}
                allowance={query.data.usage.monthly_allowance_credits}
              />

              <ul className="analytics-usage-cats">
                {query.data.usage.categories.map((cat) => (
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
    </div>
  );
}

export const page: PageModule = {
  title: "Analytics",
  path: "analytics",
  navOrder: 35,
  element: <AnalyticsPage />,
};
