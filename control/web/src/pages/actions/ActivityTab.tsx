import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import {
  ACTIVITY_STATUSES,
  ACTIVITY_STATUS_LABELS,
  type ActivityQuery,
  type ActivityStatus,
  dismissApproval,
  exportActivityCsv,
  listActivity,
  listPolicies,
} from "../../api/actions";
import { useFormatTime } from "../../app/time";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { getActivityAudit } from "./opsApi";
import { POLICIES_QUERY_KEY } from "./PoliciesTab";

function formatUtcTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${date.toISOString().slice(0, 19).replace("T", " ")} UTC`;
}

function triggerCsvDownload(csv: string, filename: string): void {
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function ActivityAuditPanel({ activityId }: { activityId: string }) {
  const formatTimestamp = useFormatTime();
  const auditQuery = useQuery({
    queryKey: ["actions", "activity", activityId, "audit"],
    queryFn: () => getActivityAudit(activityId),
  });

  if (auditQuery.isPending) return <Loading label="Loading audit trail" />;
  if (auditQuery.isError) return <ErrorNotice error={auditQuery.error} />;

  const detail = auditQuery.data;
  return (
    <div className="actions-audit-panel" role="region" aria-label={`Audit trail for ${activityId}`}>
      <div className="actions-audit-meta">
        <div>
          <span className="muted">Runs as:</span> <strong>{detail.runs_as}</strong>
        </div>
        <div>
          <span className="muted">Policy snapshot:</span> <code>{detail.policy_snapshot}</code>
        </div>
        {detail.redacted_fields.length > 0 && <div>
          <span className="muted">Scrubbed fields:</span>{" "}
          {detail.redacted_fields.map((field) => (
            <code key={field} className="actions-perm">
              {field}
            </code>
          ))}
        </div>}
      </div>

      <div className="actions-audit-grid">
        {Object.keys(detail.redacted_arguments).length > 0 && <div className="actions-audit-block">
          <h4>Redacted arguments</h4>
          <pre className="actions-audit-pre">{JSON.stringify(detail.redacted_arguments, null, 2)}</pre>
        </div>}

        <div className="actions-audit-block">
          <h4>Audit trail</h4>
          <ol className="actions-audit-timeline">
            {detail.audit_trail.map((step, idx) => (
              <li key={`${step.stage}-${idx}`} className="actions-audit-step">
                <div className="actions-audit-step-head">
                  <strong>{step.stage}</strong>
                  <span className="muted">{step.actor}</span>
                  <time className="actions-time" dateTime={step.timestamp}>
                    {formatTimestamp(step.timestamp)}
                  </time>
                </div>
                <p>{step.detail}</p>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}

export function ActivityTab() {
  const queryClient = useQueryClient();
  const dismissal = useMutation({
    mutationFn: dismissApproval,
    onSettled: () => Promise.all([
      queryClient.invalidateQueries({ queryKey: ["actions", "activity"] }),
      queryClient.invalidateQueries({ queryKey: ["approvals"] }),
    ]),
  });
  const [searchParams, setSearchParams] = useSearchParams();
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<unknown>(null);

  const rawStatus = searchParams.get("status") ?? "";
  const statusFilter = (ACTIVITY_STATUSES as readonly string[]).includes(rawStatus)
    ? (rawStatus as ActivityStatus)
    : "";
  const requesterFilter = searchParams.get("requester") ?? "";
  const startFilter = searchParams.get("start") ?? "";
  const endFilter = searchParams.get("end") ?? "";
  const actionFilter = searchParams.get("action") ?? "";
  const integrationFilter = searchParams.get("integration") ?? "";

  const currentQuery: ActivityQuery = useMemo(
    () => ({
      status: statusFilter || undefined,
      requester: requesterFilter || undefined,
      start: startFilter || undefined,
      end: endFilter || undefined,
      action: actionFilter || undefined,
      integration: integrationFilter || undefined,
    }),
    [statusFilter, requesterFilter, startFilter, endFilter, actionFilter, integrationFilter],
  );

  const policiesQuery = useQuery({
    queryKey: POLICIES_QUERY_KEY,
    queryFn: listPolicies,
    enabled: __MOCK_API__,
  });

  const baselineActivityQuery = useQuery({
    queryKey: ["actions", "activity", "baseline"],
    queryFn: () => listActivity(),
  });

  const activityQuery = useQuery({
    queryKey: ["actions", "activity", currentQuery],
    queryFn: () => listActivity(currentQuery),
    retry: false,
  });

  const policyTitleByAction = useMemo(() => {
    const map = new Map<string, string>();
    for (const policy of policiesQuery.data?.items ?? []) {
      map.set(policy.action, policy.title);
    }
    return map;
  }, [policiesQuery.data]);

  const requesterOptions = useMemo(() => {
    const set = new Set<string>();
    for (const row of baselineActivityQuery.data?.items ?? []) {
      if (row.requested_by) set.add(row.requested_by);
    }
    for (const row of activityQuery.data?.items ?? []) {
      if (row.requested_by) set.add(row.requested_by);
    }
    if (requesterFilter) set.add(requesterFilter);
    return [...set].sort();
  }, [baselineActivityQuery.data, activityQuery.data, requesterFilter]);

  const integrationOptions = useMemo(() => {
    const set = new Set<string>();
    for (const policy of policiesQuery.data?.items ?? []) set.add(policy.connection);
    for (const row of baselineActivityQuery.data?.items ?? []) {
      if (row.integration) set.add(row.integration);
    }
    if (integrationFilter) set.add(integrationFilter);
    return [...set].sort();
  }, [policiesQuery.data, baselineActivityQuery.data, integrationFilter]);

  const actionOptions = useMemo(() => {
    const set = new Set<string>();
    for (const policy of policiesQuery.data?.items ?? []) set.add(policy.action);
    for (const row of baselineActivityQuery.data?.items ?? []) {
      if (row.action) set.add(row.action);
    }
    if (actionFilter) set.add(actionFilter);
    return [...set].sort();
  }, [policiesQuery.data, baselineActivityQuery.data, actionFilter]);

  const setFilter = (
    key: "status" | "requester" | "start" | "end" | "action" | "integration",
    value: string,
  ) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next, { replace: true });
    setExpandedId(null);
    setExportError(null);
  };

  const clearFilters = () => {
    const next = new URLSearchParams(searchParams);
    next.delete("status");
    next.delete("requester");
    next.delete("start");
    next.delete("end");
    next.delete("action");
    next.delete("integration");
    setSearchParams(next, { replace: true });
    setExpandedId(null);
    setExportError(null);
  };

  const handleExportCsv = async () => {
    setExporting(true);
    setExportError(null);
    try {
      const csv = await exportActivityCsv(currentQuery);
      triggerCsvDownload(csv, "activity.csv");
    } catch (error) {
      setExportError(error);
    } finally {
      setExporting(false);
    }
  };

  const hasFilters = Boolean(
    statusFilter || requesterFilter || startFilter || endFilter || actionFilter || integrationFilter,
  );

  return (
    <section className="actions-section" aria-label="Action activity">
      <div className="actions-filters" role="search" aria-label="Filter action activity">
        <label className="actions-filter">
          <span>Status</span>
          <select
            className="actions-select"
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(event) => setFilter("status", event.target.value)}
          >
            <option value="">All statuses</option>
            {ACTIVITY_STATUSES.map((status) => (
              <option key={status} value={status}>
                {ACTIVITY_STATUS_LABELS[status]}
              </option>
            ))}
          </select>
        </label>

        <label className="actions-filter">
          <span>Requested by</span>
          <select
            className="actions-select"
            aria-label="Filter by requester"
            value={requesterFilter}
            onChange={(event) => setFilter("requester", event.target.value)}
          >
            <option value="">All requesters</option>
            {requesterOptions.map((requester) => (
              <option key={requester} value={requester}>
                {requester}
              </option>
            ))}
          </select>
        </label>

        <label className="actions-filter">
          <span>From (UTC)</span>
          <input
            type="date"
            className="actions-date"
            aria-label="Start date"
            value={startFilter}
            onChange={(event) => setFilter("start", event.target.value)}
          />
        </label>

        <label className="actions-filter">
          <span>To (UTC)</span>
          <input
            type="date"
            className="actions-date"
            aria-label="End date"
            value={endFilter}
            onChange={(event) => setFilter("end", event.target.value)}
          />
        </label>

        <label className="actions-filter">
          <span>Integration</span>
          <select
            className="actions-select"
            aria-label="Filter by integration"
            value={integrationFilter}
            onChange={(event) => setFilter("integration", event.target.value)}
          >
            <option value="">All integrations</option>
            {integrationOptions.map((integration) => (
              <option key={integration} value={integration}>
                {integration}
              </option>
            ))}
          </select>
        </label>

        <label className="actions-filter">
          <span>Action</span>
          <select
            className="actions-select"
            aria-label="Filter by action"
            value={actionFilter}
            onChange={(event) => setFilter("action", event.target.value)}
          >
            <option value="">All actions</option>
            {actionOptions.map((action) => (
              <option key={action} value={action}>
                {policyTitleByAction.get(action) ?? action}
              </option>
            ))}
          </select>
        </label>

        {hasFilters && (
          <button type="button" className="button" onClick={clearFilters}>
            Clear filters
          </button>
        )}

        <button
          type="button"
          className="button actions-export-btn"
          disabled={exporting}
          onClick={() => void handleExportCsv()}
        >
          {exporting ? "Exporting..." : "Export CSV"}
        </button>
      </div>

      {exportError ? <ErrorNotice error={exportError} /> : null}

      {dismissal.isError && <ErrorNotice error={dismissal.error} />}
      {activityQuery.isPending ? (
        <Loading label="Loading action activity" />
      ) : activityQuery.isError ? (
        <ErrorNotice error={activityQuery.error} onRetry={() => void activityQuery.refetch()} />
      ) : activityQuery.data.items.length === 0 ? (
        hasFilters ? (
          <EmptyState title="No matching action activity">
            No action proposals match the selected filters.
          </EmptyState>
        ) : (
          <EmptyState title="No action activity yet">
            Proposed and executed actions will appear here.
          </EmptyState>
        )
      ) : (
        <div className="actions-table-wrap">
          <table className="actions-table">
            <thead>
              <tr>
                <th scope="col">Time (UTC)</th>
                <th scope="col">Integration</th>
                <th scope="col">Action</th>
                <th scope="col">Investigation</th>
                <th scope="col">Requested by</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {activityQuery.data.items.map((row) => {
                const title = policyTitleByAction.get(row.action);
                const isExpanded = expandedId === row.id;
                return (
                  <Fragment key={row.id}>
                    <tr>
                      <td className="actions-time">
                        <time dateTime={row.time} title={row.time}>
                          {formatUtcTimestamp(row.time)}
                        </time>
                      </td>
                      <td>{row.integration}</td>
                      <td>
                        <div className="actions-name-row">
                          <div className="actions-name">
                            {title && <span className="actions-title">{title}</span>}
                            <code className="actions-code">{row.action}</code>
                          </div>
                          <button
                            type="button"
                            className="button actions-expand-btn"
                            aria-expanded={isExpanded}
                            aria-label={`${isExpanded ? "Hide" : "Inspect"} audit for ${row.id}`}
                            onClick={() => setExpandedId(isExpanded ? null : row.id)}
                          >
                            {isExpanded ? "Hide" : "Inspect"}
                          </button>
                        </div>
                      </td>
                      <td>
                        {row.investigation_id ? (
                          <Link to={`/investigations/${row.investigation_id}`}>{row.investigation_id}</Link>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                      <td>{row.requested_by || <span className="muted">—</span>}</td>
                      <td>
                        <span className={`actions-badge actions-badge-${row.status}`}>
                          {ACTIVITY_STATUS_LABELS[row.status]}
                        </span>
                        {row.status === "needs_approval" && (
                          <button
                            type="button"
                            className="button button-secondary"
                            disabled={dismissal.isPending}
                            onClick={() => dismissal.mutate(row.id)}
                          >
                            Dismiss
                          </button>
                        )}
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr className="actions-audit-row">
                        <td colSpan={6}>
                          <ActivityAuditPanel activityId={row.id} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
