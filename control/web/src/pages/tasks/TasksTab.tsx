import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { useFormatTime } from "../../app/time";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import {
  createTask,
  listTasks,
  runTaskNow,
  type ScheduledTask,
  setTaskStatus,
  type TaskDestinationKind,
  type TaskRun,
  type TaskStatus,
  type TaskTriggerKind,
} from "./api";

const TRIGGER_LABEL: Record<TaskTriggerKind, string> = {
  cron: "Cron",
  webhook: "Webhook",
  alert: "Alert",
};

const DEST_LABEL: Record<TaskDestinationKind, string> = {
  slack: "Slack",
  email: "Email",
  webhook: "Webhook",
};

export function TasksTab() {
  const queryClient = useQueryClient();
  const formatTime = useFormatTime();

  const [triggerFilter, setTriggerFilter] = useState<TaskTriggerKind | "">("");
  const [statusFilter, setStatusFilter] = useState<TaskStatus | "">("");
  const [search, setSearch] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [lastRunBanner, setLastRunBanner] = useState<{ taskId: string; taskName: string; run: TaskRun } | null>(null);

  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newService, setNewService] = useState("orders-sync");
  const [newTriggerKind, setNewTriggerKind] = useState<TaskTriggerKind>("cron");
  const [newTriggerExpr, setNewTriggerExpr] = useState("0 8 * * 1-5");
  const [newDestKind, setNewDestKind] = useState<TaskDestinationKind>("slack");
  const [newDestTarget, setNewDestTarget] = useState("#commerce-oncall");

  const tasksQuery = useQuery({
    queryKey: ["tasks", "list", triggerFilter, statusFilter, search],
    queryFn: () =>
      listTasks({
        trigger: triggerFilter || undefined,
        status: statusFilter || undefined,
        q: search.trim() || undefined,
      }),
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
  };

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: TaskStatus }) => setTaskStatus(id, status),
    onSuccess: invalidate,
  });

  const runMutation = useMutation({
    mutationFn: (task: ScheduledTask) => runTaskNow(task.id).then((res) => ({ taskName: task.name, ...res })),
    onSuccess: ({ task, taskName, run }) => {
      setLastRunBanner({ taskId: task.id, taskName, run });
      invalidate();
    },
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createTask({
        name: newName.trim(),
        description: newDesc.trim(),
        service: newService.trim(),
        trigger_kind: newTriggerKind,
        trigger_expression: newTriggerExpr.trim(),
        destination_kind: newDestKind,
        destination_target: newDestTarget.trim(),
      }),
    onSuccess: () => {
      setNewName("");
      setNewDesc("");
      setShowCreate(false);
      invalidate();
    },
  });

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    createMutation.mutate();
  };

  return (
    <div className="tasks-page">
      {lastRunBanner && (
        <div className="tasks-banner" role="status">
          <span>
            Simulated run completed for <strong>{lastRunBanner.taskName}</strong>: {lastRunBanner.run.summary}
          </span>
          <Link to={`/tasks/${lastRunBanner.taskId}`} className="button small">
            View run report
          </Link>
        </div>
      )}

      <section className="tasks-filters" aria-label="Filter tasks">
        <div className="tasks-filter-field is-grow">
          <label htmlFor="tasks-search">Search tasks</label>
          <input
            id="tasks-search"
            type="search"
            className="tasks-input"
            placeholder="Search by name, service, or trigger…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="tasks-filter-field">
          <label htmlFor="tasks-trigger">Trigger</label>
          <select
            id="tasks-trigger"
            className="tasks-select"
            value={triggerFilter}
            onChange={(e) => setTriggerFilter(e.target.value as TaskTriggerKind | "")}
          >
            <option value="">All triggers</option>
            <option value="cron">Cron</option>
            <option value="webhook">Webhook</option>
            <option value="alert">Alert</option>
          </select>
        </div>

        <div className="tasks-filter-field">
          <label htmlFor="tasks-status">Status</label>
          <select
            id="tasks-status"
            className="tasks-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as TaskStatus | "")}
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="paused">Paused</option>
          </select>
        </div>

        <button type="button" className="button primary" onClick={() => setShowCreate((v) => !v)}>
          {showCreate ? "Cancel" : "+ New task"}
        </button>
      </section>

      {showCreate && (
        <form className="task-create-form" onSubmit={handleCreate} aria-label="Create new task">
          <h2>New scheduled or event-triggered task</h2>
          <div className="task-form-grid">
            <input
              aria-label="Task name"
              className="tasks-input"
              placeholder="Task name (e.g. Weekly Error Budget Audit)"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              required
            />
            <input
              aria-label="Task service"
              className="tasks-input"
              placeholder="Service (e.g. orders-sync)"
              value={newService}
              onChange={(e) => setNewService(e.target.value)}
            />
            <select
              aria-label="Trigger type"
              className="tasks-select"
              value={newTriggerKind}
              onChange={(e) => setNewTriggerKind(e.target.value as TaskTriggerKind)}
            >
              <option value="cron">Cron schedule</option>
              <option value="webhook">Webhook event</option>
              <option value="alert">Alert rule</option>
            </select>
            <input
              aria-label="Trigger expression"
              className="tasks-input"
              placeholder="Cron expression, webhook path, or alert rule"
              value={newTriggerExpr}
              onChange={(e) => setNewTriggerExpr(e.target.value)}
            />
            <select
              aria-label="Destination type"
              className="tasks-select"
              value={newDestKind}
              onChange={(e) => setNewDestKind(e.target.value as TaskDestinationKind)}
            >
              <option value="slack">Slack channel</option>
              <option value="email">Email</option>
              <option value="webhook">Webhook</option>
            </select>
            <input
              aria-label="Destination target"
              className="tasks-input"
              placeholder="#channel, email, or webhook URL"
              value={newDestTarget}
              onChange={(e) => setNewDestTarget(e.target.value)}
            />
          </div>
          <input
            aria-label="Task description"
            className="tasks-input"
            placeholder="What should Cinipal check and report?"
            value={newDesc}
            onChange={(e) => setNewDesc(e.target.value)}
          />
          <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
            <button type="submit" className="button primary" disabled={createMutation.isPending || !newName.trim()}>
              {createMutation.isPending ? "Creating…" : "Create task"}
            </button>
          </div>
        </form>
      )}

      {tasksQuery.isPending ? (
        <Loading label="Loading tasks" />
      ) : tasksQuery.isError ? (
        <ErrorNotice error={tasksQuery.error} onRetry={() => void tasksQuery.refetch()} />
      ) : tasksQuery.data.items.length === 0 ? (
        <EmptyState title="No tasks match these filters">
          Create a scheduled or event-triggered task to automate recurring checks and digests.
        </EmptyState>
      ) : (
        <ul className="tasks-list" aria-label="Scheduled and event-triggered tasks">
          {tasksQuery.data.items.map((task) => {
            const latestRun = task.runs[0];
            return (
              <li key={task.id} className={`task-card ${task.status === "paused" ? "is-paused" : ""}`}>
                <div className="task-card-top">
                  <div className="task-card-badges">
                    <span className={`task-pill task-status-${task.status}`}>
                      {task.status === "active" ? "Active" : "Paused"}
                    </span>
                    <span className={`task-pill task-trigger-${task.trigger.kind}`}>
                      {TRIGGER_LABEL[task.trigger.kind]} · {task.trigger.label}
                    </span>
                    <span className="task-code-pill">{task.service}</span>
                  </div>

                  <div className="task-card-actions">
                    <button
                      type="button"
                      className="button small primary"
                      disabled={runMutation.isPending}
                      onClick={() => runMutation.mutate(task)}
                    >
                      Run now
                    </button>
                    <button
                      type="button"
                      className="button small"
                      disabled={statusMutation.isPending}
                      onClick={() =>
                        statusMutation.mutate({
                          id: task.id,
                          status: task.status === "active" ? "paused" : "active",
                        })
                      }
                    >
                      {task.status === "active" ? "Pause" : "Resume"}
                    </button>
                  </div>
                </div>

                <div>
                  <Link to={`/tasks/${task.id}`} className="task-title-link">
                    {task.name}
                  </Link>
                </div>

                <p className="task-desc">{task.description}</p>

                <div className="task-meta-row">
                  <div className="task-dest-chips">
                    {task.destinations.map((dest) => (
                      <span key={dest.id} className="task-dest-chip">
                        {DEST_LABEL[dest.kind]}: {dest.target}
                      </span>
                    ))}
                  </div>
                  <span>
                    {latestRun ? (
                      <>
                        Last run:{" "}
                        <strong className={`task-pill task-run-${latestRun.status}`}>{latestRun.status}</strong>{" "}
                        {formatTime(latestRun.started_at)} · {task.runs.length}{" "}
                        {task.runs.length === 1 ? "run" : "runs"}
                      </>
                    ) : (
                      "No runs yet"
                    )}
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
