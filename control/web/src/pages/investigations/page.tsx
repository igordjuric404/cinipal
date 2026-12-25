import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, Outlet, useSearchParams } from "react-router";
import {
  type Alert,
  type Investigation,
  type InvestigationSource,
  type InvestigationStatus,
  listAlerts,
  listInvestigations,
  startInvestigation,
} from "../../api/investigations";
import type { PageModule } from "../../app/pages";
import { can, useMe } from "../../auth/session";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { Composer } from "./Composer";
import { InvestigationRunPage } from "./InvestigationRunPage";
import "./investigations.css";

type Tab = "investigations" | "alerts";
type Scope = "mine" | "all";

const STATUS_LABEL: Record<InvestigationStatus, string> = {
  queued: "Queued",
  running: "Running",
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

function formatExactTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

function startedByLabel(row: Investigation): string {
  if (row.started_by) return row.started_by.email;
  if (row.source === "worker") return "Worker";
  return "—";
}

function InvestigationsTab({ scope }: { scope: Scope }) {
  const query = useInfiniteQuery({
    queryKey: ["investigations", scope],
    queryFn: ({ pageParam }) => listInvestigations({ scope, cursor: pageParam }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });

  if (query.isPending) return <Loading label="Loading investigations" />;
  if (query.isError && !query.data) {
    return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;
  }

  const seen = new Set<string>();
  const rows: Investigation[] = [];
  for (const page of query.data?.pages ?? []) {
    for (const item of page.items) {
      if (!seen.has(item.id)) {
        seen.add(item.id);
        rows.push(item);
      }
    }
  }

  if (rows.length === 0) {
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
      <div className="inv-table-wrap">
        <table className="inv-table">
          <thead>
            <tr>
              <th scope="col">Investigation</th>
              <th scope="col">Status</th>
              <th scope="col">Source</th>
              <th scope="col">Started by</th>
              <th scope="col">Age</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>
                  <div className="inv-title-cell">
                    <Link to={`/investigations/${row.id}`} className="inv-title-link">
                      {row.title}
                    </Link>
                    {row.service && <span className="inv-sub">{row.service}</span>}
                  </div>
                </td>
                <td className="inv-nowrap">
                  <span className={`inv-badge status-${row.status}`}>{STATUS_LABEL[row.status]}</span>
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
            ))}
          </tbody>
        </table>
      </div>

      {query.isFetchNextPageError && (
        <div className="inv-footer">
          <ErrorNotice error={query.error} onRetry={() => void query.fetchNextPage()} />
        </div>
      )}

      <div className="inv-footer">
        <p className="muted">
          Showing {rows.length} {rows.length === 1 ? "investigation" : "investigations"}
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
  const client = useQueryClient();
  const [lastStarted, setLastStarted] = useState<Investigation | null>(null);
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

  const alerts = query.data.items;

  if (alerts.length === 0) {
    return (
      <EmptyState title="No alerts right now">
        Incoming alerts from your monitoring integrations will appear here.
      </EmptyState>
    );
  }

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
              return (
                <tr key={alert.id}>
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
  const tab: Tab = searchParams.get("tab") === "alerts" ? "alerts" : "investigations";
  const [adminScope, setAdminScope] = useState<Scope>("all");
  const scope: Scope = canReadAll ? adminScope : "mine";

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
          </button>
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
      ) : (
        <section id="panel-alerts" role="tabpanel" aria-labelledby="tab-alerts">
          <AlertsTab canRun={canRun} onViewInvestigations={() => setTab("investigations")} />
        </section>
      )}
    </>
  );
}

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
