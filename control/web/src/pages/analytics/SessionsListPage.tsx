import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { getAnalyticsSessions } from "./api";

const METRIC_LABELS: Record<string, string> = {
  sessions: "All sessions",
  active_users: "Active user sessions",
  sessions_per_user: "Sessions per user",
  new_users: "New user sessions",
};

function formatMetricLabel(metric: string, value: string | null): string {
  if (METRIC_LABELS[metric]) return METRIC_LABELS[metric]!;
  if (metric.startsWith("origin:")) return `Origin: ${metric.slice("origin:".length)}`;
  if (metric.startsWith("user:")) return `User: ${metric.slice("user:".length)}`;
  if (metric.startsWith("channel:")) return `Channel: ${metric.slice("channel:".length)}`;
  if (metric.startsWith("investigator:")) return `Investigator: ${metric.slice("investigator:".length)}`;
  return value ? `${metric}: ${value}` : metric;
}

function formatUtcTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "UTC",
  }).format(date) + " UTC";
}

export function AnalyticsSessionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const metric = searchParams.get("metric") ?? "sessions";
  const windowParam = searchParams.get("window") ?? "7d";
  const value = searchParams.get("value");
  const period = searchParams.get("period") === "previous" ? "previous" : "current";
  const sort = searchParams.get("sort") === "started_at" ? "started_at" : "-started_at";
  const cursor = searchParams.get("cursor") ?? undefined;

  const query = useQuery({
    queryKey: ["analytics", "sessions", metric, windowParam, value ?? "", period, sort, cursor],
    queryFn: () =>
      getAnalyticsSessions({
        metric,
        window: windowParam,
        value: value ?? undefined,
        period,
        sort,
        cursor,
      }),
  });

  const updateParam = (key: string, nextValue: string) => {
    const next = new URLSearchParams(searchParams);
    if (key !== "cursor") next.delete("cursor");
    if (nextValue) next.set(key, nextValue);
    else next.delete(key);
    setSearchParams(next, { replace: true });
  };

  const backRange = windowParam === "7d" || windowParam === "30d" || windowParam === "90d" ? windowParam : "30d";

  return (
    <div className="analytics-page">
      <PageHeader
        title="Analytics sessions"
        actions={
          <div className="analytics-header-actions">
            <div className="analytics-range-group" role="group" aria-label="Period">
              <button
                type="button"
                className="analytics-range-btn"
                aria-pressed={period === "current"}
                onClick={() => updateParam("period", "current")}
              >
                Current period
              </button>
              <button
                type="button"
                className="analytics-range-btn"
                aria-pressed={period === "previous"}
                onClick={() => updateParam("period", "previous")}
              >
                Previous period
              </button>
            </div>
            <div className="analytics-range-group" role="group" aria-label="Sort order">
              <button
                type="button"
                className="analytics-range-btn"
                aria-pressed={sort === "-started_at"}
                onClick={() => updateParam("sort", "-started_at")}
              >
                Newest first
              </button>
              <button
                type="button"
                className="analytics-range-btn"
                aria-pressed={sort === "started_at"}
                onClick={() => updateParam("sort", "started_at")}
              >
                Oldest first
              </button>
            </div>
            <Link to={`/analytics?range=${backRange}`} className="button">
              Back to Analytics
            </Link>
          </div>
        }
      />

      {query.isPending ? (
        <Loading label="Loading sessions" />
      ) : query.isError ? (
        <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <section className="analytics-panel" aria-labelledby="sessions-list-heading">
          <div className="analytics-panel-head">
            <div>
              <h2 id="sessions-list-heading">
                {formatMetricLabel(query.data.metric, value)} · {query.data.total.toLocaleString("en-US")}{" "}
                {query.data.total === 1 ? "session" : "sessions"} on this page
              </h2>
              <p className="muted analytics-panel-sub">
                Window: {formatUtcTimestamp(query.data.window.start)} to {formatUtcTimestamp(query.data.window.end)} (
                {query.data.period})
              </p>
            </div>
          </div>

          {query.data.items.length === 0 ? (
            <EmptyState title="No sessions in this window">
              No sessions matched {formatMetricLabel(query.data.metric, value)} for the selected period.
            </EmptyState>
          ) : (
            <div className="analytics-table-wrap">
              <table className="analytics-table" aria-label="Analytics sessions list">
                <thead>
                  <tr>
                    <th scope="col">Investigation</th>
                    <th scope="col">User</th>
                    <th scope="col">Origin</th>
                    <th scope="col">Channel</th>
                    <th scope="col">Started (UTC)</th>
                  </tr>
                </thead>
                <tbody>
                  {query.data.items.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <Link to={`/investigations/${item.id}`} className="analytics-inv-link">
                          {item.investigation_name}
                        </Link>
                      </td>
                      <td>{item.user ?? <span className="muted">Automated alert</span>}</td>
                      <td>
                        <span className="analytics-pill analytics-pill-muted">{item.origin}</span>
                      </td>
                      <td>{item.slack_channel_id ? <code>{item.slack_channel_id}</code> : <span className="muted">—</span>}</td>
                      <td>{formatUtcTimestamp(item.started_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {(cursor || query.data.next_cursor) && <div className="analytics-header-actions">
            {cursor && <button type="button" className="button" onClick={() => updateParam("cursor", "")}>First page</button>}
            {query.data.next_cursor && <button type="button" className="button"
              onClick={() => updateParam("cursor", query.data.next_cursor!)}>Next page</button>}
          </div>}
        </section>
      )}
    </div>
  );
}
