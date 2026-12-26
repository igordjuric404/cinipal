import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useMemo, useState } from "react";
import { Link, Outlet, useSearchParams } from "react-router";
import {
  type Alert,
  type Investigation,
  type InvestigationDecision,
  type InvestigationSource,
  type InvestigationStatus,
  listAlerts,
  listInvestigations,
  startInvestigation,
} from "../../api/investigations";
import type { PageModule } from "../../app/pages";
import { useFormatTime } from "../../app/time";
import { can, useMe } from "../../auth/session";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { ApprovalsTab } from "../actions/ApprovalsTab";
import { Composer } from "./Composer";
import { lazy } from "react";
import {
  buildInvestigationsCsv,
  downloadCsv,
  formatDayHeading,
  InvestigationsChart,
  isoDayKey,
} from "./InvestigationsChart";
import type { DepthMode, EnrichedAlert, EnrichedInvestigation, SeverityLevel } from "./types";
import "./investigations.css";

type Tab = "investigations" | "alerts" | "approvals";
type Scope = "mine" | "all";
type RangePreset = "24h" | "7d" | "30d" | "custom";

const STATUS_LABEL: Record<InvestigationStatus, string> = {
  queued: "Queued",
  running: "Running",
  paused_spend: "Awaiting spend review",
  stopping: "Stopping",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

const SOURCE_LABEL: Record<InvestigationSource, string> = {
  alert: "Alert",
  manual: "Manual",
  worker: "Worker",
  api: "API",
  slack: "Slack",
};

const SEVERITY_LABEL: Record<Alert["severity"], string> = {
  critical: "Critical",
  warning: "Warning",
  info: "Info",
};

const STATE_LABEL: Record<Alert["state"], string> = {
  firing: "Firing",
  resolved: "Resolved",
};

const DEPTH_LABEL: Record<DepthMode, string> = {
  default: "Default",
  lightning: "Lightning",
};

function formatAge(iso: string): string {
  const diffMs = Math.max(0, Date.now() - new Date(iso).getTime());
  const minutes = Math.floor(diffMs / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

function startedByLabel(row: Investigation): string {
  if (row.started_by) return row.started_by.email;
  if (row.source === "worker") return "Worker";
  return "—";
}

function withinRange(iso: string, preset: RangePreset, customStart: string, customEnd: string): boolean {
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return true;
  const now = Date.now();
  if (preset === "24h") return ts >= now - 24 * 3_600_000;
  if (preset === "7d") return ts >= now - 7 * 86_400_000;
  if (preset === "30d") return ts >= now - 30 * 86_400_000;
  const startMs = customStart ? Date.parse(`${customStart}T00:00:00Z`) : null;
  const endMs = customEnd ? Date.parse(`${customEnd}T23:59:59.999Z`) : null;
  if (startMs !== null && !Number.isNaN(startMs) && ts < startMs) return false;
  if (endMs !== null && !Number.isNaN(endMs) && ts > endMs) return false;
  return true;
}

const DECISION_LABEL: Record<InvestigationDecision, string> = {
  closed: "Closed",
  escalated: "Escalated",
  would_close: "Would close",
  would_escalate: "Would escalate",
  none: "No decision",
};

function InvestigationsTab({ scope }: { scope: Scope }) {
  const formatExactTime = useFormatTime();
  const [rangePreset, setRangePreset] = useState<RangePreset>("30d");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [searchText, setSearchText] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [decisionFilter, setDecisionFilter] = useState<InvestigationDecision | "all">("all");
  const [sourceFilter, setSourceFilter] = useState<string>("all");
  const [serviceFilter, setServiceFilter] = useState<string>("all");
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [depthFilter, setDepthFilter] = useState<string>("all");
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() => new Set());
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  const query = useInfiniteQuery({
    queryKey: ["investigations", scope, decisionFilter],
    queryFn: ({ pageParam }) => listInvestigations({
      scope, cursor: pageParam, decision: decisionFilter === "all" ? undefined : decisionFilter,
    }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });

  const allRows = useMemo(() => {
    const seen = new Set<string>();
    const list: EnrichedInvestigation[] = [];
    for (const page of query.data?.pages ?? []) {
      for (const item of page.items) {
        if (!seen.has(item.id)) {
          seen.add(item.id);
          list.push(item as EnrichedInvestigation);
        }
      }
    }
    return list;
  }, [query.data]);

  const services = useMemo(() => {
    const set = new Set<string>();
    for (const row of allRows) {
      if (row.service) set.add(row.service);
    }
    return [...set].sort();
  }, [allRows]);

  const rangedRows = useMemo(
    () => allRows.filter((row) => withinRange(row.created_at, rangePreset, customStart, customEnd)),
    [allRows, rangePreset, customStart, customEnd],
  );

  const filteredRows = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    return rangedRows.filter((row) => {
      if (selectedDay && isoDayKey(row.created_at) !== selectedDay) return false;
      if (statusFilter !== "all" && row.status !== statusFilter) return false;
      if (sourceFilter !== "all" && row.source !== sourceFilter) return false;
      if (serviceFilter !== "all" && (row.service ?? "") !== serviceFilter) return false;
      if (severityFilter !== "all" && (row.severity ?? "warning") !== severityFilter) return false;
      if (depthFilter !== "all" && (row.depth_mode ?? "default") !== depthFilter) return false;
      if (q) {
        const hay = [
          row.title,
          row.id,
          row.service ?? "",
          row.started_by?.email ?? "",
          row.alert_labels?.namespace ?? "",
          row.alert_labels?.cluster ?? "",
          row.alert_labels?.rule_id ?? "",
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [rangedRows, selectedDay, statusFilter, sourceFilter, serviceFilter, severityFilter, depthFilter, searchText]);

  const groupedByDay = useMemo(() => {
    const groups: { dayKey: string; heading: string; rows: EnrichedInvestigation[] }[] = [];
    const byKey = new Map<string, EnrichedInvestigation[]>();
    for (const row of filteredRows) {
      const key = isoDayKey(row.created_at);
      const bucket = byKey.get(key);
      if (bucket) bucket.push(row);
      else byKey.set(key, [row]);
    }
    for (const [dayKey, rows] of byKey.entries()) {
      groups.push({ dayKey, heading: formatDayHeading(dayKey), rows });
    }
    return groups;
  }, [filteredRows]);

  const hasActiveFilters =
    Boolean(searchText.trim()) ||
    Boolean(selectedDay) ||
    decisionFilter !== "all" ||
    statusFilter !== "all" ||
    sourceFilter !== "all" ||
    serviceFilter !== "all" ||
    severityFilter !== "all" ||
    depthFilter !== "all" ||
    rangePreset !== "30d";

  const resetFilters = () => {
    setRangePreset("30d");
    setCustomStart("");
    setCustomEnd("");
    setSelectedDay(null);
    setSearchText("");
    setStatusFilter("all");
    setDecisionFilter("all");
    setSourceFilter("all");
    setServiceFilter("all");
    setSeverityFilter("all");
    setDepthFilter("all");
  };

  const toggleExpand = (id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleExportCsv = () => {
    const csv = buildInvestigationsCsv(filteredRows);
    downloadCsv(`cinipal-investigations-${rangePreset}.csv`, csv);
    setExportNotice(`Exported ${filteredRows.length} ${filteredRows.length === 1 ? "row" : "rows"} to CSV.`);
  };

  if (query.isPending) return <Loading label="Loading investigations" />;
  if (query.isError && !query.data) {
    return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;
  }

  if (allRows.length === 0) {
    return (
      <EmptyState title="No investigations yet">
        {scope === "all"
          ? "No investigations have been run in this organization yet."
          : "Investigations you start or open, and Worker investigations, will appear here."}
      </EmptyState>
    );
  }

  return (
    <>
      <div className="inv-controls-stack">
        <div className="inv-range-row">
          <div className="inv-scope" role="group" aria-label="Time range">
            {(["24h", "7d", "30d", "custom"] as const).map((preset) => (
              <button
                key={preset}
                type="button"
                aria-pressed={rangePreset === preset}
                onClick={() => {
                  setRangePreset(preset);
                  setSelectedDay(null);
                }}
              >
                {preset === "custom" ? "Custom" : preset}
              </button>
            ))}
          </div>

          {rangePreset === "custom" && (
            <div className="inv-custom-range">
              <label htmlFor="range-start" className="sr-only">
                Start date
              </label>
              <input
                id="range-start"
                type="date"
                className="inv-input inv-date-input"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
              />
              <span className="muted">to</span>
              <label htmlFor="range-end" className="sr-only">
                End date
              </label>
              <input
                id="range-end"
                type="date"
                className="inv-input inv-date-input"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
              />
            </div>
          )}

          <div className="inv-range-actions">
            {hasActiveFilters && (
              <button type="button" className="button" onClick={resetFilters}>
                Reset filters
              </button>
            )}
            <button type="button" className="button" onClick={handleExportCsv}>
              Export CSV
            </button>
          </div>
        </div>

        {exportNotice && (
          <p className="muted inv-panel-hint" role="status">
            {exportNotice}
          </p>
        )}

        <InvestigationsChart rows={rangedRows} selectedDay={selectedDay} onSelectDay={setSelectedDay} />

        <div className="inv-filter-bar" role="search" aria-label="Filter investigations">
          <label htmlFor="inv-search" className="sr-only">
            Search investigations
          </label>
          <input
            id="inv-search"
            type="search"
            className="inv-input inv-search-input"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            placeholder="Search title, service, cluster, rule ID…"
          />

          <select
            aria-label="Filter by status"
            className="inv-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="all">All statuses</option>
            {(Object.keys(STATUS_LABEL) as InvestigationStatus[]).map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s]}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by decision"
            className="inv-select"
            value={decisionFilter}
            onChange={(e) => setDecisionFilter(e.target.value as InvestigationDecision | "all")}
          >
            <option value="all">All decisions</option>
            {Object.entries(DECISION_LABEL).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>

          <select
            aria-label="Filter by source"
            className="inv-select"
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
          >
            <option value="all">All sources</option>
            {(Object.keys(SOURCE_LABEL) as InvestigationSource[]).map((s) => (
              <option key={s} value={s}>
                {SOURCE_LABEL[s]}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by service"
            className="inv-select"
            value={serviceFilter}
            onChange={(e) => setServiceFilter(e.target.value)}
          >
            <option value="all">All services</option>
            {services.map((svc) => (
              <option key={svc} value={svc}>
                {svc}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by severity"
            className="inv-select"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
          >
            <option value="all">All severities</option>
            {(Object.keys(SEVERITY_LABEL) as SeverityLevel[]).map((sev) => (
              <option key={sev} value={sev}>
                {SEVERITY_LABEL[sev]}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by depth mode"
            className="inv-select"
            value={depthFilter}
            onChange={(e) => setDepthFilter(e.target.value)}
          >
            <option value="all">All depth modes</option>
            <option value="default">Default</option>
            <option value="lightning">Lightning</option>
          </select>
        </div>
      </div>

      {filteredRows.length === 0 ? (
        <EmptyState title="No matching investigations">
          No investigations match the current filters.{" "}
          <button type="button" className="inv-link-btn" onClick={resetFilters}>
            Reset filters
          </button>
        </EmptyState>
      ) : (
        <div className="inv-table-wrap">
          <table className="inv-table">
            <thead>
              <tr>
                <th scope="col" className="inv-expand-col">
                  <span className="sr-only">Expand</span>
                </th>
                <th scope="col">Investigation</th>
                <th scope="col">Status</th>
                <th scope="col">Decision</th>
                <th scope="col">Severity</th>
                <th scope="col">Mode</th>
                <th scope="col">Source</th>
                <th scope="col">Started by</th>
                <th scope="col">Age</th>
              </tr>
            </thead>
            <tbody>
              {groupedByDay.map((group) => (
                <Fragment key={group.dayKey}>
                  <tr className="inv-day-group-row">
                    <td colSpan={9}>
                      <strong>{group.heading}</strong>
                      <span className="inv-count">{group.rows.length}</span>
                    </td>
                  </tr>
                  {group.rows.map((row) => {
                    const expanded = expandedIds.has(row.id);
                    const sev = row.severity ?? "warning";
                    const mode = row.depth_mode ?? "default";
                    return (
                      <Fragment key={row.id}>
                        <tr>
                          <td className="inv-expand-col">
                            <button
                              type="button"
                              className="inv-expand-btn"
                              aria-expanded={expanded}
                              aria-label={`${expanded ? "Collapse" : "Expand"} labels for ${row.title}`}
                              onClick={() => toggleExpand(row.id)}
                            >
                              {expanded ? "▾" : "▸"}
                            </button>
                          </td>
                          <td>
                            <div className="inv-title-cell">
                              <Link to={`/investigations/${row.id}`} className="inv-title-link">
                                {row.title}
                              </Link>
                              <div className="inv-title-meta">
                                {row.service && <span className="inv-sub">{row.service}</span>}
                                {row.confidence !== undefined && (
                                  <span className="inv-sub">· {row.confidence}% confidence</span>
                                )}
                              </div>
                            </div>
                          </td>
                          <td className="inv-nowrap">
                            <span className={`inv-badge status-${row.status}`}>{STATUS_LABEL[row.status]}</span>
                          </td>
                          <td className="inv-nowrap">{DECISION_LABEL[row.decision ?? "none"]}</td>
                          <td className="inv-nowrap">
                            <span className={`inv-badge severity-${sev}`}>{SEVERITY_LABEL[sev]}</span>
                          </td>
                          <td className="inv-nowrap">
                            <span className={`inv-badge mode-${mode}`}>{DEPTH_LABEL[mode]}</span>
                          </td>
                          <td className="inv-nowrap">
                            <span className="inv-badge">{SOURCE_LABEL[row.source]}</span>
                          </td>
                          <td className="inv-nowrap">{startedByLabel(row)}</td>
                          <td className="inv-nowrap muted">
                            <time dateTime={row.created_at} title={formatExactTime(row.created_at)}>
                              {formatAge(row.created_at)}
                            </time>
                          </td>
                        </tr>
                        {expanded && (
                          <tr className="inv-expanded-row">
                            <td colSpan={9}>
                              <div className="inv-label-grid">
                                <span className="inv-label-pill">
                                  <span className="muted">source</span>{" "}
                                  <code>{row.alert_labels?.source ?? row.source}</code>
                                </span>
                                <span className="inv-label-pill">
                                  <span className="muted">namespace</span>{" "}
                                  <code>{row.alert_labels?.namespace ?? "prod-orders"}</code>
                                </span>
                                <span className="inv-label-pill">
                                  <span className="muted">cluster</span>{" "}
                                  <code>{row.alert_labels?.cluster ?? "eu-west-1a"}</code>
                                </span>
                                <span className="inv-label-pill">
                                  <span className="muted">rule_id</span>{" "}
                                  <code>{row.alert_labels?.rule_id ?? row.id}</code>
                                </span>
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {query.isFetchNextPageError && (
        <div className="inv-footer">
          <ErrorNotice error={query.error} onRetry={() => void query.fetchNextPage()} />
        </div>
      )}

      <div className="inv-footer">
        <p className="muted">
          Showing {filteredRows.length} {filteredRows.length === 1 ? "investigation" : "investigations"}
        </p>
        {query.hasNextPage && (
          <button
            type="button"
            className="button"
            onClick={() => void query.fetchNextPage()}
            disabled={query.isFetchingNextPage}
          >
            {query.isFetchingNextPage ? "Loading more…" : "Load more"}
          </button>
        )}
      </div>
    </>
  );
}

function AlertsTab({ canRun, onViewInvestigations }: { canRun: boolean; onViewInvestigations: () => void }) {
  const formatExactTime = useFormatTime();
  const client = useQueryClient();
  const [lastStarted, setLastStarted] = useState<Investigation | null>(null);
  const [expandedAlerts, setExpandedAlerts] = useState<Set<string>>(() => new Set());
  const query = useQuery({
    queryKey: ["alerts"],
    queryFn: listAlerts,
  });

  const start = useMutation({
    mutationFn: (alertId: string) => startInvestigation({ alert_id: alertId }),
    onSuccess: (started) => {
      setLastStarted(started);
      void client.invalidateQueries({ queryKey: ["alerts"] });
      void client.invalidateQueries({ queryKey: ["investigations"] });
    },
  });

  if (query.isPending) return <Loading label="Loading alerts" />;
  if (query.isError) return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;

  const alerts = query.data.items as EnrichedAlert[];

  if (alerts.length === 0) {
    return (
      <EmptyState title="No alerts right now">
        Incoming alerts from your monitoring integrations will appear here.
      </EmptyState>
    );
  }

  const toggleExpand = (id: string) => {
    setExpandedAlerts((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  return (
    <>
      {lastStarted && (
        <div className="inv-banner" role="status">
          <p>
            Started investigation <strong>{lastStarted.title}</strong>.
          </p>
          <div className="inv-banner-actions">
            <Link to={`/investigations/${lastStarted.id}`} className="button">
              Open investigation
            </Link>
            <button type="button" className="button" onClick={onViewInvestigations}>
              View in Investigations
            </button>
          </div>
        </div>
      )}

      {start.isError && (
        <div className="inv-error-gap">
          <ErrorNotice error={start.error} />
        </div>
      )}

      <div className="inv-table-wrap">
        <table className="inv-table">
          <thead>
            <tr>
              <th scope="col" className="inv-expand-col">
                <span className="sr-only">Expand</span>
              </th>
              <th scope="col">Alert</th>
              <th scope="col">Severity</th>
              <th scope="col">State</th>
              <th scope="col">Age</th>
              <th scope="col" className="inv-actions-col">
                Investigation
              </th>
            </tr>
          </thead>
          <tbody>
            {alerts.map((alert) => {
              const startingThis = start.isPending && start.variables === alert.id;
              const expanded = expandedAlerts.has(alert.id);
              return (
                <Fragment key={alert.id}>
                  <tr>
                    <td className="inv-expand-col">
                      <button
                        type="button"
                        className="inv-expand-btn"
                        aria-expanded={expanded}
                        aria-label={`${expanded ? "Collapse" : "Expand"} labels for ${alert.name}`}
                        onClick={() => toggleExpand(alert.id)}
                      >
                        {expanded ? "▾" : "▸"}
                      </button>
                    </td>
                    <td>
                      <div className="inv-title-cell">
                        <strong>{alert.name}</strong>
                        <span className="inv-sub">{alert.service}</span>
                      </div>
                    </td>
                    <td className="inv-nowrap">
                      <span className={`inv-badge severity-${alert.severity}`}>{SEVERITY_LABEL[alert.severity]}</span>
                    </td>
                    <td className="inv-nowrap">
                      <span className={`inv-badge state-${alert.state}`}>{STATE_LABEL[alert.state]}</span>
                    </td>
                    <td className="inv-nowrap muted">
                      <time dateTime={alert.started_at} title={formatExactTime(alert.started_at)}>
                        {formatAge(alert.started_at)}
                      </time>
                    </td>
                    <td className="inv-actions-col">
                      {alert.investigation_id ? (
                        <Link to={`/investigations/${alert.investigation_id}`} className="button">
                          Open investigation
                        </Link>
                      ) : canRun ? (
                        <button
                          type="button"
                          className="button primary"
                          disabled={startingThis}
                          onClick={() => start.mutate(alert.id)}
                        >
                          {startingThis ? "Starting…" : "Start investigation"}
                        </button>
                      ) : (
                        <span className="muted">No investigation</span>
                      )}
                    </td>
                  </tr>
                  {expanded && alert.labels && (
                    <tr className="inv-expanded-row">
                      <td colSpan={6}>
                        <div className="inv-label-grid">
                          <span className="inv-label-pill">
                            <span className="muted">source</span> <code>{alert.labels.source}</code>
                          </span>
                          <span className="inv-label-pill">
                            <span className="muted">namespace</span> <code>{alert.labels.namespace}</code>
                          </span>
                          <span className="inv-label-pill">
                            <span className="muted">cluster</span> <code>{alert.labels.cluster}</code>
                          </span>
                          <span className="inv-label-pill">
                            <span className="muted">rule_id</span> <code>{alert.labels.rule_id}</code>
                          </span>
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

function InvestigationsPage() {
  const me = useMe();
  const canReadAll = can(me, "investigations.read_all");
  const canRun = can(me, "investigations.run");
  const [searchParams, setSearchParams] = useSearchParams();
  const canApprove = can(me, "actions.approve");
  const selectedTab = searchParams.get("tab");
  const tab: Tab = selectedTab === "alerts" || (canApprove && selectedTab === "approvals")
    ? selectedTab : "investigations";
  const [adminScope, setAdminScope] = useState<Scope>("all");
  const scope: Scope = canReadAll ? adminScope : "mine";

  const invCountQuery = useQuery({
    queryKey: ["investigations-count", scope],
    queryFn: () => listInvestigations({ scope, limit: 100 }),
  });
  const alertsCountQuery = useQuery({
    queryKey: ["alerts"],
    queryFn: listAlerts,
  });

  const setTab = (nextTab: Tab) => {
    const next = new URLSearchParams(searchParams);
    if (nextTab === "investigations") next.delete("tab");
    else next.set("tab", nextTab);
    setSearchParams(next, { replace: true });
  };

  return (
    <>
      <PageHeader
        title="Investigations"
        actions={
          <Link to="/chat" className="button">
            Open chat
          </Link>
        }
      />
      <div className="inv-toolbar">
        <div className="inv-tabs" role="tablist" aria-label="Investigations sections">
          <button
            id="tab-investigations"
            type="button"
            role="tab"
            className="inv-tab"
            aria-selected={tab === "investigations"}
            aria-controls="panel-investigations"
            onClick={() => setTab("investigations")}
          >
            Investigations
            {invCountQuery.data && (
              <span className="inv-count" aria-hidden="true" data-testid="tab-count-investigations">
                {invCountQuery.data.items.length}
              </span>
            )}
          </button>
          <button
            id="tab-alerts"
            type="button"
            role="tab"
            className="inv-tab"
            aria-selected={tab === "alerts"}
            aria-controls="panel-alerts"
            onClick={() => setTab("alerts")}
          >
            Alerts
            {alertsCountQuery.data && (
              <span className="inv-count" aria-hidden="true" data-testid="tab-count-alerts">
                {alertsCountQuery.data.items.length}
              </span>
            )}
          </button>
          {canApprove && (
            <button
              id="tab-approvals"
              type="button"
              role="tab"
              className="inv-tab"
              aria-selected={tab === "approvals"}
              aria-controls="panel-approvals"
              onClick={() => setTab("approvals")}
            >
              Approvals
            </button>
          )}
        </div>

        {tab === "investigations" && canReadAll && (
          <div className="inv-scope" role="group" aria-label="Investigation scope">
            <button type="button" aria-pressed={scope === "all"} onClick={() => setAdminScope("all")}>
              All
            </button>
            <button type="button" aria-pressed={scope === "mine"} onClick={() => setAdminScope("mine")}>
              Mine
            </button>
          </div>
        )}
      </div>

      {tab === "investigations" ? (
        <section id="panel-investigations" role="tabpanel" aria-labelledby="tab-investigations">
          <Composer canRun={canRun} />
          <InvestigationsTab scope={scope} />
        </section>
      ) : tab === "alerts" ? (
        <section id="panel-alerts" role="tabpanel" aria-labelledby="tab-alerts">
          <AlertsTab canRun={canRun} onViewInvestigations={() => setTab("investigations")} />
        </section>
      ) : (
        <section id="panel-approvals" role="tabpanel" aria-labelledby="tab-approvals">
          <ApprovalsTab />
        </section>
      )}
    </>
  );
}

const InvestigationRunPage = lazy(() => import("./InvestigationRunPage").then((module) => ({ default: module.InvestigationRunPage })));

export const page: PageModule = {
  title: "Investigations",
  path: "investigations",
  navOrder: 10,
  element: <Outlet />,
  children: [
    { index: true, element: <InvestigationsPage /> },
    { path: ":id", element: <InvestigationRunPage /> },
  ],
};
