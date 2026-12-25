import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { useFormatTime } from "../../app/time";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { ISSUE_STATUS_ORDER, type IssueSeverity, type IssueStatus, listIssues } from "./api";

const SEVERITY_LABEL: Record<IssueSeverity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
};

const STATUS_LABEL: Record<IssueStatus, string> = {
  open: "Open",
  investigating: "Investigating",
  fixing: "Fixing",
  monitoring: "Monitoring",
  resolved: "Resolved",
};

export function IssuesListPage() {
  const formatTime = useFormatTime();
  const [severity, setSeverity] = useState<IssueSeverity | "">("");
  const [status, setStatus] = useState<IssueStatus | "">("");
  const [service, setService] = useState<string>("");
  const [search, setSearch] = useState<string>("");

  const allIssuesQuery = useQuery({
    queryKey: ["issues", "all-summary"],
    queryFn: () => listIssues({}),
  });

  const filteredQuery = useQuery({
    queryKey: ["issues", "list", severity, status, service, search],
    queryFn: () =>
      listIssues({
        severity: severity || undefined,
        status: status || undefined,
        service: service || undefined,
        q: search.trim() || undefined,
      }),
  });

  const services = useMemo(() => {
    const set = new Set<string>();
    for (const item of allIssuesQuery.data?.items ?? []) {
      set.add(item.service);
    }
    return [...set].sort();
  }, [allIssuesQuery.data?.items]);

  const kpis = useMemo(() => {
    const items = allIssuesQuery.data?.items ?? [];
    return {
      active: items.filter((i) => i.status !== "resolved").length,
      criticalHigh: items.filter((i) => (i.severity === "critical" || i.severity === "high") && i.status !== "resolved").length,
      inProgress: items.filter((i) => i.status === "fixing" || i.status === "monitoring").length,
      resolved: items.filter((i) => i.status === "resolved").length,
    };
  }, [allIssuesQuery.data?.items]);

  const hasFilters = Boolean(severity || status || service || search.trim());

  const clearFilters = () => {
    setSeverity("");
    setStatus("");
    setService("");
    setSearch("");
  };

  return (
    <div className="issues-page">
      <PageHeader
        title="Issues"
        actions={
          <Link to="/investigations" className="button">
            View investigations
          </Link>
        }
      />

      <section className="issues-kpi-strip" aria-label="Issue summary metrics">
        <div className="issues-kpi-card">
          <span className="issues-kpi-label">Active issues</span>
          <span className="issues-kpi-value">{kpis.active}</span>
        </div>
        <div className="issues-kpi-card">
          <span className="issues-kpi-label">Critical / High</span>
          <span className="issues-kpi-value">{kpis.criticalHigh}</span>
        </div>
        <div className="issues-kpi-card">
          <span className="issues-kpi-label">Fixing / Monitoring</span>
          <span className="issues-kpi-value">{kpis.inProgress}</span>
        </div>
        <div className="issues-kpi-card">
          <span className="issues-kpi-label">Resolved</span>
          <span className="issues-kpi-value">{kpis.resolved}</span>
        </div>
      </section>

      <section className="issues-filters" aria-label="Filter issues">
        <div className="issues-filter-field is-grow">
          <label htmlFor="issues-search">Search</label>
          <input
            id="issues-search"
            type="search"
            className="issues-input"
            placeholder="Search by key, title, summary, or owner…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="issues-filter-field">
          <label htmlFor="issues-severity">Severity</label>
          <select
            id="issues-severity"
            className="issues-select"
            value={severity}
            onChange={(e) => setSeverity(e.target.value as IssueSeverity | "")}
          >
            <option value="">All severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </div>

        <div className="issues-filter-field">
          <label htmlFor="issues-status">Status</label>
          <select
            id="issues-status"
            className="issues-select"
            value={status}
            onChange={(e) => setStatus(e.target.value as IssueStatus | "")}
          >
            <option value="">All statuses</option>
            {ISSUE_STATUS_ORDER.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s]}
              </option>
            ))}
          </select>
        </div>

        <div className="issues-filter-field">
          <label htmlFor="issues-service">Service</label>
          <select
            id="issues-service"
            className="issues-select"
            value={service}
            onChange={(e) => setService(e.target.value)}
          >
            <option value="">All services</option>
            {services.map((svc) => (
              <option key={svc} value={svc}>
                {svc}
              </option>
            ))}
          </select>
        </div>

        {hasFilters && (
          <button type="button" className="button" onClick={clearFilters}>
            Clear filters
          </button>
        )}
      </section>

      {filteredQuery.isPending ? (
        <Loading label="Loading issues" />
      ) : filteredQuery.isError ? (
        <ErrorNotice error={filteredQuery.error} onRetry={() => void filteredQuery.refetch()} />
      ) : filteredQuery.data.items.length === 0 ? (
        <EmptyState title="No issues match these filters">
          {hasFilters ? "Try broadening or clearing your filters." : "Correlated incident issues will appear here."}
        </EmptyState>
      ) : (
        <ul className="issues-list" aria-label="Issues list">
          {filteredQuery.data.items.map((issue) => (
            <li key={issue.id} className="issue-card">
              <div className="issue-card-top">
                <div className="issue-card-identity">
                  <span className="issue-key">{issue.key}</span>
                  <span className={`issue-pill issue-sev-${issue.severity}`}>{SEVERITY_LABEL[issue.severity]}</span>
                  <span className={`issue-pill issue-status-${issue.status}`}>{STATUS_LABEL[issue.status]}</span>
                  <span className="issue-service-pill">{issue.service}</span>
                </div>
                <time dateTime={issue.updated_at} className="muted" style={{ fontSize: 12 }}>
                  Updated {formatTime(issue.updated_at)}
                </time>
              </div>

              <div>
                <Link to={`/issues/${issue.id}`} className="issue-title-link">
                  {issue.title}
                </Link>
              </div>

              <p className="issue-summary">{issue.summary}</p>

              <div className="issue-card-footer">
                <div className="issue-counts">
                  <span className="issue-count-chip">
                    {issue.investigation_count} {issue.investigation_count === 1 ? "investigation" : "investigations"}
                  </span>
                  <span className="issue-count-chip">
                    {issue.alert_count} {issue.alert_count === 1 ? "alert" : "alerts"}
                  </span>
                </div>
                <span>Owner: {issue.owner}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
