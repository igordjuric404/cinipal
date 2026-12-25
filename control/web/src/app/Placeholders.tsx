import { Link } from "react-router";
import { PageHeader } from "../ui/PageHeader";
import { EmptyState } from "../ui/states";
import type { PageModule } from "./pages";
import { useFormatTime } from "./time";
import { getWorkspaceTasks, toggleWorkspaceTask, useWorkspaceSubscription } from "./workspaceStore";

interface PlaceholderConfig {
  path: string;
  title: string;
  lead: string;
  details: string;
  ctaLabel: string;
  ctaTo: string;
}

const PLACEHOLDER_CONFIGS: PlaceholderConfig[] = [
  {
    path: "on-call",
    title: "On-call",
    lead: "Schedules, escalation policies, and active paging rotations.",
    details: "Connect PagerDuty or Opsgenie in Integrations to route live alerts into automated Cinipal triage.",
    ctaLabel: "Configure integrations",
    ctaTo: "/integrations",
  },
  {
    path: "workers",
    title: "Workers",
    lead: "Scheduled autonomous monitors that check services and SLOs on a cadence.",
    details: "Worker runs automatically appear in Investigations with full evidence and reports.",
    ctaLabel: "View investigations",
    ctaTo: "/investigations",
  },
  {
    path: "issues",
    title: "Issues",
    lead: "Recurring incident patterns and correlated alert groups across services.",
    details: "Start a chat or investigation to correlate related alerts and track remediation status.",
    ctaLabel: "Open chat",
    ctaTo: "/chat",
  },
  {
    path: "analytics",
    title: "Analytics",
    lead: "MTTR trends, investigation volume, and automated resolution metrics.",
    details: "Usage and metering telemetry will populate here once production metering is enabled.",
    ctaLabel: "View usage in Settings",
    ctaTo: "/settings/usage",
  },
];

function PlaceholderPage({ config }: { config: PlaceholderConfig }) {
  return (
    <div className="placeholder-page">
      <PageHeader
        title={config.title}
        actions={
          <Link to={config.ctaTo} className="button">
            {config.ctaLabel}
          </Link>
        }
      />
      <div className="placeholder-card">
        <p className="placeholder-lead">{config.lead}</p>
        <p className="muted">{config.details}</p>
      </div>
    </div>
  );
}

function TasksPlaceholderPage() {
  useWorkspaceSubscription();
  const formatTime = useFormatTime();
  const tasks = getWorkspaceTasks();

  return (
    <div className="placeholder-page">
      <PageHeader
        title="Tasks"
        actions={
          <Link to="/chat" className="button">
            Open chat
          </Link>
        }
      />
      {tasks.length === 0 ? (
        <EmptyState title="No follow-up tasks yet">
          Create tasks directly from Cinipal responses in <Link to="/chat">Chat</Link> to track remediation follow-ups.
        </EmptyState>
      ) : (
        <ul className="placeholder-task-list">
          {tasks.map((task) => (
            <li key={task.id} className={`placeholder-task-item ${task.status === "done" ? "is-done" : ""}`}>
              <label className="placeholder-task-check">
                <input
                  type="checkbox"
                  checked={task.status === "done"}
                  onChange={() => toggleWorkspaceTask(task.id)}
                />
                <span>{task.title}</span>
              </label>
              <div className="placeholder-task-meta">
                {task.sourceChatId && (
                  <Link to={`/chat/${task.sourceChatId}`} className="placeholder-task-link">
                    From chat
                  </Link>
                )}
                <time dateTime={task.createdAt} className="muted">
                  {formatTime(task.createdAt)}
                </time>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export const placeholderPages: PageModule[] = [
  ...PLACEHOLDER_CONFIGS.map((config) => ({
    title: config.title,
    path: config.path,
    navOrder: null,
    element: <PlaceholderPage config={config} />,
  })),
  {
    title: "Tasks",
    path: "tasks",
    navOrder: null,
    element: <TasksPlaceholderPage />,
  },
];
