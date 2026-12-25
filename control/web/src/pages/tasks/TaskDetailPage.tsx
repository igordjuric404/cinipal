import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { useFormatTime } from "../../app/time";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  getTask,
  runTaskNow,
  setTaskStatus,
  type TaskDestination,
  type TaskDestinationKind,
  type TaskTriggerKind,
  type ToolPermissionOverride,
  updateTaskDestinations,
  updateTaskPermissions,
} from "./api";
import { ReportRenderer } from "./ReportRenderer";

const TRIGGER_LABEL: Record<TaskTriggerKind, string> = {
  cron: "Cron",
  webhook: "Webhook",
  alert: "Alert",
};

const DEST_LABEL: Record<TaskDestinationKind, string> = {
  slack: "Slack channel",
  email: "Email",
  webhook: "Webhook",
};

const DEFAULT_PERM_LABEL: Record<"allow" | "require_approval" | "deny", string> = {
  allow: "Allow",
  require_approval: "Require approval",
  deny: "Deny",
};

export function TaskDetailPage() {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  const formatTime = useFormatTime();

  const [expandedRuns, setExpandedRuns] = useState<Record<string, boolean>>({});
  const [statusNote, setStatusNote] = useState<string | null>(null);
  const [destKind, setDestKind] = useState<TaskDestinationKind>("slack");
  const [destTarget, setDestTarget] = useState("");

  const queryKey = ["tasks", "detail", id];

  const taskQuery = useQuery({
    queryKey,
    queryFn: () => getTask(id),
    enabled: Boolean(id),
  });

  const syncTask = (updated: Awaited<ReturnType<typeof getTask>>) => {
    queryClient.setQueryData(queryKey, updated);
    void queryClient.invalidateQueries({ queryKey: ["tasks", "list"] });
  };

  const runMutation = useMutation({
    mutationFn: () => runTaskNow(id),
    onSuccess: ({ task, run }) => {
      syncTask(task);
      setExpandedRuns((prev) => ({ ...prev, [run.id]: true }));
      setStatusNote(`Simulated run ${run.id} completed (${run.duration_seconds}s) and report expanded below.`);
    },
  });

  const statusMutation = useMutation({
    mutationFn: (status: "active" | "paused") => setTaskStatus(id, status),
    onSuccess: (updated) => {
      syncTask(updated);
      setStatusNote(`Task ${updated.status === "active" ? "resumed" : "paused"}.`);
    },
  });

  const destinationsMutation = useMutation({
    mutationFn: (destinations: TaskDestination[]) => updateTaskDestinations(id, destinations),
    onSuccess: (updated) => {
      syncTask(updated);
      setDestTarget("");
      setStatusNote("Output destinations updated.");
    },
  });

  const permissionsMutation = useMutation({
    mutationFn: (permissions: { tool: string; override: ToolPermissionOverride }[]) =>
      updateTaskPermissions(id, permissions),
    onSuccess: (updated) => {
      syncTask(updated);
      setStatusNote("Per-task tool permission overrides saved.");
    },
  });

  if (taskQuery.isPending) return <Loading label="Loading task" />;
  if (taskQuery.isError) {
    return <ErrorNotice error={taskQuery.error} onRetry={() => void taskQuery.refetch()} />;
  }

  const task = taskQuery.data;

  const isRunExpanded = (runId: string, index: number) => {
    if (runId in expandedRuns) return Boolean(expandedRuns[runId]);
    return index === 0;
  };

  const toggleRun = (runId: string, currentlyExpanded: boolean) => {
    setExpandedRuns((prev) => ({ ...prev, [runId]: !currentlyExpanded }));
  };

  const handleAddDestination = (e: React.FormEvent) => {
    e.preventDefault();
    if (!destTarget.trim()) return;
    const next: TaskDestination[] = [
      ...task.destinations,
      { id: "", kind: destKind, target: destTarget.trim(), enabled: true },
    ];
    destinationsMutation.mutate(next);
  };

  const handleRemoveDestination = (destId: string) => {
    destinationsMutation.mutate(task.destinations.filter((d) => d.id !== destId));
  };

  const handleToggleDestination = (destId: string) => {
    destinationsMutation.mutate(
      task.destinations.map((d) => (d.id === destId ? { ...d, enabled: !d.enabled } : d)),
    );
  };

  const handlePermissionChange = (tool: string, override: ToolPermissionOverride) => {
    const next = task.tool_permissions.map((perm) => ({
      tool: perm.tool,
      override: perm.tool === tool ? override : perm.override,
    }));
    permissionsMutation.mutate(next);
  };

  return (
    <div className="task-detail">
      <div>
        <Link to="/tasks" className="task-back-link">
          ← Back to Tasks
        </Link>
      </div>

      <PageHeader
        title={task.name}
        actions={
          <div className="task-card-actions">
            <button
              type="button"
              className="button primary"
              disabled={runMutation.isPending}
              onClick={() => runMutation.mutate()}
            >
              {runMutation.isPending ? "Running…" : "Run now"}
            </button>
            <button
              type="button"
              className="button"
              disabled={statusMutation.isPending}
              onClick={() => statusMutation.mutate(task.status === "active" ? "paused" : "active")}
            >
              {task.status === "active" ? "Pause" : "Resume"}
            </button>
          </div>
        }
      />

      <div className="task-card-badges">
        <span className={`task-pill task-status-${task.status}`}>
          {task.status === "active" ? "Active" : "Paused"}
        </span>
        <span className={`task-pill task-trigger-${task.trigger.kind}`}>
          {TRIGGER_LABEL[task.trigger.kind]} · {task.trigger.label}
        </span>
        <span className="task-code-pill">{task.trigger.expression}</span>
        <span className="task-code-pill">{task.service}</span>
      </div>

      <p className="task-desc">{task.description}</p>

      {statusNote && (
        <div className="tasks-banner" role="status">
          <span>{statusNote}</span>
        </div>
      )}

      <div className="task-detail-grid">
        <section className="task-panel" aria-label="Run history">
          <div className="task-panel-header">
            <h2>Run history ({task.runs.length})</h2>
            {task.trigger.next_run_at && task.status === "active" && (
              <span className="muted" style={{ fontSize: 12 }}>
                Next scheduled run: {formatTime(task.trigger.next_run_at)}
              </span>
            )}
          </div>

          {task.runs.length === 0 ? (
            <EmptyState title="No runs yet">
              Click <strong>Run now</strong> above to execute a simulated run and generate a report.
            </EmptyState>
          ) : (
            <ul className="task-run-list">
              {task.runs.map((run, index) => {
                const expanded = isRunExpanded(run.id, index);
                return (
                  <li key={run.id} className="task-run-item">
                    <div className="task-run-head">
                      <div className="task-card-badges">
                        <span className={`task-pill task-run-${run.status}`}>{run.status}</span>
                        <span className="task-code-pill">{run.id}</span>
                        <span className="task-dest-chip">{run.report_format.toUpperCase()} report</span>
                        <span className="muted" style={{ fontSize: 12 }}>
                          {run.trigger_source} · {run.duration_seconds}s · {formatTime(run.started_at)}
                        </span>
                      </div>
                      <button
                        type="button"
                        className="button small"
                        aria-expanded={expanded}
                        onClick={() => toggleRun(run.id, expanded)}
                      >
                        {expanded ? "Hide report" : "Expand report"}
                      </button>
                    </div>

                    <p style={{ fontSize: 14 }}>{run.summary}</p>

                    {run.delivered_to.length > 0 && (
                      <p className="muted" style={{ fontSize: 12 }}>
                        Delivered to: {run.delivered_to.join(" · ")}
                      </p>
                    )}

                    {expanded && <ReportRenderer format={run.report_format} content={run.report_content} />}
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <div className="task-detail-side">
          <section className="task-panel" aria-label="Output destinations">
            <h2>Output destinations</h2>
            {task.destinations.length === 0 ? (
              <p className="muted" style={{ fontSize: 13 }}>
                No output destinations configured yet.
              </p>
            ) : (
              <ul style={{ display: "grid", gap: 8 }}>
                {task.destinations.map((dest) => (
                  <li key={dest.id} className="task-dest-row">
                    <div>
                      <strong>{DEST_LABEL[dest.kind]}</strong>: <code>{dest.target}</code>
                    </div>
                    <div className="task-card-actions">
                      <button
                        type="button"
                        className="button small"
                        disabled={destinationsMutation.isPending}
                        onClick={() => handleToggleDestination(dest.id)}
                      >
                        {dest.enabled ? "Enabled" : "Disabled"}
                      </button>
                      <button
                        type="button"
                        className="button small"
                        disabled={destinationsMutation.isPending}
                        onClick={() => handleRemoveDestination(dest.id)}
                      >
                        Remove
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}

            <form onSubmit={handleAddDestination} style={{ display: "grid", gap: 8, paddingTop: 8, borderTop: "1px solid var(--line)" }}>
              <label htmlFor="dest-target" style={{ fontSize: 13, fontWeight: 600 }}>
                Add output destination
              </label>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                <select
                  aria-label="New destination kind"
                  className="tasks-select"
                  value={destKind}
                  onChange={(e) => setDestKind(e.target.value as TaskDestinationKind)}
                >
                  <option value="slack">Slack channel</option>
                  <option value="email">Email</option>
                  <option value="webhook">Webhook</option>
                </select>
                <input
                  id="dest-target"
                  className="tasks-input"
                  style={{ flex: 1, minWidth: 160 }}
                  placeholder={
                    destKind === "slack"
                      ? "#channel-name"
                      : destKind === "email"
                        ? "team@cinipal.test"
                        : "https://hooks.internal/endpoint"
                  }
                  value={destTarget}
                  onChange={(e) => setDestTarget(e.target.value)}
                />
                <button
                  type="submit"
                  className="button primary"
                  disabled={destinationsMutation.isPending || !destTarget.trim()}
                >
                  Add
                </button>
              </div>
            </form>
          </section>

          <section className="task-panel" aria-label="Per-task tool permission overrides">
            <h2>Tool permission overrides</h2>
            <p className="muted" style={{ fontSize: 13 }}>
              Override workspace defaults for tools invoked during this task&apos;s autonomous runs.
            </p>
            <ul className="task-perm-list">
              {task.tool_permissions.map((perm) => (
                <li key={perm.tool} className="task-perm-row">
                  <div className="task-perm-info">
                    <span className="task-perm-label">{perm.label}</span>
                    <span className="task-perm-default">
                      Workspace default: {DEFAULT_PERM_LABEL[perm.workspace_default]}
                    </span>
                  </div>
                  <select
                    aria-label={`Permission override for ${perm.label}`}
                    className="tasks-select"
                    value={perm.override}
                    disabled={permissionsMutation.isPending}
                    onChange={(e) => handlePermissionChange(perm.tool, e.target.value as ToolPermissionOverride)}
                  >
                    <option value="inherit">Inherit default</option>
                    <option value="allow">Allow</option>
                    <option value="require_approval">Require approval</option>
                    <option value="deny">Deny</option>
                  </select>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
