import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { api, type Page } from "../../api/client";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";

export interface FeedbackSignal {
  id: string;
  investigation_id: string;
  investigation_href: string;
  direction: "up" | "down";
  description: string | null;
  user_id: string;
  source: string;
  created_at: string | null;
  alert_name: string | null;
  investigation_status: string | null;
}

const listFeedback = (direction?: string) =>
  api.get<Page<FeedbackSignal>>("/api/v1/analytics/feedback", direction ? { direction } : undefined);

export function AnalyticsFeedbackPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const raw = searchParams.get("direction") ?? "";
  const direction = raw === "up" || raw === "down" ? raw : "";

  const query = useQuery({
    queryKey: ["analytics", "feedback", direction],
    queryFn: () => listFeedback(direction || undefined),
    placeholderData: (previous) => previous,
  });

  const setDirection = (value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value === "up" || value === "down") next.set("direction", value);
    else next.delete("direction");
    setSearchParams(next, { replace: true });
  };

  return (
    <div className="analytics-page">
      <PageHeader title="Feedback" />
      <p className="muted">Thumbs up and thumbs down across investigations.</p>
      <div className="analytics-range-group" role="group" aria-label="Filter by direction">
        <button type="button" className="analytics-range-btn" aria-pressed={direction === ""} onClick={() => setDirection("")}>
          All
        </button>
        <button type="button" className="analytics-range-btn" aria-pressed={direction === "up"} onClick={() => setDirection("up")}>
          Thumbs up
        </button>
        <button
          type="button"
          className="analytics-range-btn"
          aria-pressed={direction === "down"}
          onClick={() => setDirection("down")}
        >
          Thumbs down
        </button>
      </div>
      {query.isPending && <Loading label="Loading feedback" />}
      {query.isError && <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />}
      {query.data && query.data.items.length === 0 && (
        <EmptyState title="No feedback yet">Thumbs signals from investigations appear here.</EmptyState>
      )}
      {query.data && query.data.items.length > 0 && (
        <table className="analytics-table">
          <thead>
            <tr>
              <th>Direction</th>
              <th>Investigation</th>
              <th>Alert</th>
              <th>Description</th>
              <th>User</th>
              <th>When</th>
            </tr>
          </thead>
          <tbody>
            {query.data.items.map((row) => (
              <tr key={row.id}>
                <td>{row.direction === "up" ? "Thumbs up" : "Thumbs down"}</td>
                <td>
                  <Link to={row.investigation_href}>{row.investigation_id}</Link>
                </td>
                <td>{row.alert_name ?? "—"}</td>
                <td>{row.description ?? "—"}</td>
                <td>{row.user_id}</td>
                <td>{row.created_at ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
