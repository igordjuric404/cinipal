import { useQuery } from "@tanstack/react-query";
import { Fragment, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import {
  type ActionActivity,
  listActivity,
  listPolicies,
  type ProposalStatus,
} from "../../api/actions";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { getActivityAudit } from "./opsApi";
import { POLICIES_QUERY_KEY } from "./PoliciesTab";

const STATUS_LABELS: Record<ProposalStatus, string> = {
  pending: "Pending",
  approved: "Approved",
  denied: "Denied",
  expired: "Expired",
  failed: "Failed",
  unknown: "Unknown",
};

const ALL_STATUSES: ProposalStatus[] = ["pending", "approved", "denied", "expired", "failed", "unknown"];

const DENIAL_LABELS: Record<NonNullable<ActionActivity["denial_reason"]>, string> = {
  not_linked: "Slack user not linked",
  bot: "Bot cannot approve",
  no_run_right: "Missing investigation run permission",
  missing_action_rights: "Missing required action rights",
};

function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function ActivityAuditPanel({ activityId }: { activityId: string }) {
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
        <div>
          <span className="muted">Scrubbed fields:</span>{" "}
          {detail.redacted_fields.map((field) => (
            <code key={field} className="actions-perm">
              {field}
            </code>
          ))}
        </div>
      </div>

      <div className="actions-audit-grid">
        <div className="actions-audit-block">
          <h4>Redacted arguments</h4>
          <pre className="actions-audit-pre">{JSON.stringify(detail.redacted_arguments, null, 2)}</pre>
        </div>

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
  const [searchParams, setSearchParams] = useSearchParams();
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const actionFilter = searchParams.get("action") ?? "";
  const connectionFilter = searchParams.get("connection") ?? "";
  const rawStatus = searchParams.get("status") ?? "";
  const statusFilter = (ALL_STATUSES as string[]).includes(rawStatus) ? (rawStatus as ProposalStatus) : "";

  const policiesQuery = useQuery({
    queryKey: POLICIES_QUERY_KEY,
    queryFn: listPolicies,
  });

  const activityQuery = useQuery({
    queryKey: ["actions", "activity", { action: actionFilter, connection: connectionFilter, status: statusFilter }],
    queryFn: () =>
      listActivity({
        action: actionFilter || undefined,
        connection: connectionFilter || undefined,
        status: statusFilter || undefined,
      }),
  });

  const policyTitleByAction = useMemo(() => {
    const map = new Map<string, string>();
    for (const policy of policiesQuery.data?.items ?? []) {
      map.set(policy.action, policy.title);
    }
    return map;
  }, [policiesQuery.data]);

  const actionOptions = useMemo(() => {
    const set = new Set<string>();
    for (const policy of policiesQuery.data?.items ?? []) set.add(policy.action);
    for (const row of activityQuery.data?.items ?? []) set.add(row.action);
    if (actionFilter) set.add(actionFilter);
    return [...set].sort();
  }, [policiesQuery.data, activityQuery.data, actionFilter]);

  const connectionOptions = useMemo(() => {
    const set = new Set<string>();
    for (const policy of policiesQuery.data?.items ?? []) set.add(policy.connection);
    for (const row of activityQuery.data?.items ?? []) set.add(row.connection);
    if (connectionFilter) set.add(connectionFilter);
    return [...set].sort();
  }, [policiesQuery.data, activityQuery.data, connectionFilter]);

  const setFilter = (key: "action" | "connection" | "status", value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next, { replace: true });
    setExpandedId(null);
  };

  const clearFilters = () => {
    const next = new URLSearchParams(searchParams);
    next.delete("action");
    next.delete("connection");
    next.delete("status");
    setSearchParams(next, { replace: true });
    setExpandedId(null);
  };

  const hasFilters = Boolean(actionFilter || connectionFilter || statusFilter);

  return (
    <section className="actions-section" aria-label="Action activity">
      <div className="actions-filters" role="search" aria-label="Filter action activity">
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

        <label className="actions-filter">
          <span>Connection</span>
          <select
            className="actions-select"
            aria-label="Filter by connection"
            value={connectionFilter}
            onChange={(event) => setFilter("connection", event.target.value)}
          >
            <option value="">All connections</option>
            {connectionOptions.map((connection) => (
              <option key={connection} value={connection}>
                {connection}
              </option>
            ))}
          </select>
        </label>

        <label className="actions-filter">
          <span>Status</span>
          <select
            className="actions-select"
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(event) => setFilter("status", event.target.value)}
          >
            <option value="">All statuses</option>
            {ALL_STATUSES.map((status) => (
              <option key={status} value={status}>
                {STATUS_LABELS[status]}
              </option>
            ))}
          </select>
        </label>

        {hasFilters && (
          <button type="button" className="button" onClick={clearFilters}>
            Clear filters
          </button>
        )}
      </div>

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
                <th scope="col">Action</th>
                <th scope="col">Connection</th>
                <th scope="col">Status</th>
                <th scope="col">Approver / Reason</th>
                <th scope="col">Investigation</th>
                <th scope="col">Proposed</th>
                <th scope="col">Decided</th>
                <th scope="col">Audit</th>
              </tr>
            </thead>
            <tbody>
              {activityQuery.data.items.map((row) => {
                const title = policyTitleByAction.get(row.action);
                const isExpanded = expandedId === row.id;
                return (
                  <Fragment key={row.id}>
                    <tr>
                      <td>
                        <div className="actions-name">
                          {title && <span className="actions-title">{title}</span>}
                          <code className="actions-code">{row.action}</code>
                        </div>
                      </td>
                      <td>{row.connection}</td>
                      <td>
                        <span className={`actions-badge actions-badge-${row.status}`}>
                          {STATUS_LABELS[row.status]}
                        </span>
                      </td>
                      <td>
                        <div className="actions-decision">
                          {row.approved_by && <span title={row.approved_by.id}>{row.approved_by.email}</span>}
                          {row.denial_reason && (
                            <span className="actions-denial" title={row.denial_reason}>
                              {DENIAL_LABELS[row.denial_reason]}
                            </span>
                          )}
                          {!row.approved_by && !row.denial_reason && <span className="muted">—</span>}
                        </div>
                      </td>
                      <td>
                        <Link to={`/investigations/${row.investigation_id}`}>{row.investigation_id}</Link>
                      </td>
                      <td className="actions-time">
                        <time dateTime={row.proposed_at} title={row.proposed_at}>
                          {formatTimestamp(row.proposed_at)}
                        </time>
                      </td>
                      <td className="actions-time">
                        {row.decided_at ? (
                          <time dateTime={row.decided_at} title={row.decided_at}>
                            {formatTimestamp(row.decided_at)}
                          </time>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="button actions-expand-btn"
                          aria-expanded={isExpanded}
                          aria-label={`${isExpanded ? "Hide" : "Inspect"} audit for ${row.id}`}
                          onClick={() => setExpandedId(isExpanded ? null : row.id)}
                        >
                          {isExpanded ? "Hide" : "Inspect"}
                        </button>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr className="actions-audit-row">
                        <td colSpan={8}>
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
