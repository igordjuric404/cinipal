import { api, type Page } from "../../api/client";

export type TaskTriggerKind = "cron" | "webhook" | "alert";
export type TaskStatus = "active" | "paused";
export type TaskDestinationKind = "slack" | "email" | "webhook";
export type TaskRunStatus = "succeeded" | "warning" | "failed";
export type TaskReportFormat = "markdown" | "html";
export type ToolPermissionOverride = "inherit" | "allow" | "require_approval" | "deny";

export interface TaskTrigger {
  kind: TaskTriggerKind;
  expression: string;
  label: string;
  next_run_at: string | null;
}

export interface TaskDestination {
  id: string;
  kind: TaskDestinationKind;
  target: string;
  enabled: boolean;
}

export interface TaskRun {
  id: string;
  status: TaskRunStatus;
  trigger_source: "scheduled" | "manual" | "webhook" | "alert";
  started_at: string;
  duration_seconds: number;
  summary: string;
  report_format: TaskReportFormat;
  report_content: string;
  delivered_to: string[];
}

export interface TaskToolPermission {
  tool: string;
  label: string;
  workspace_default: "allow" | "require_approval" | "deny";
  override: ToolPermissionOverride;
}

export interface ScheduledTask {
  id: string;
  name: string;
  description: string;
  service: string;
  status: TaskStatus;
  trigger: TaskTrigger;
  destinations: TaskDestination[];
  tool_permissions: TaskToolPermission[];
  runs: TaskRun[];
  owner: string;
  updated_at: string;
}

export interface PublishedAppVersion {
  version: string;
  summary: string;
  author: string;
  created_at: string;
  rolled_back_from?: string | null;
}

export interface PublishedApp {
  id: string;
  slug: string;
  name: string;
  description: string;
  category: "Dashboard" | "Runbook App" | "SLO Tracker" | "Triage Tool";
  author: string;
  pinned: boolean;
  published: boolean;
  share_url: string;
  active_version: string;
  views_30d: number;
  updated_at: string;
  versions: PublishedAppVersion[];
}

export interface AppStarterTemplate {
  id: string;
  name: string;
  category: PublishedApp["category"];
  description: string;
  highlights: string[];
}

export interface PublishedAppsPayload {
  apps: PublishedApp[];
  templates: AppStarterTemplate[];
}

const TASKS_BASE = "/api/v1/tasks";
const APPS_BASE = "/api/v1/apps";

export const listTasks = (filter: { trigger?: TaskTriggerKind; status?: TaskStatus; q?: string } = {}) =>
  api.get<Page<ScheduledTask>>(TASKS_BASE, {
    trigger: filter.trigger,
    status: filter.status,
    q: filter.q,
  });

export const getTask = (id: string) => api.get<ScheduledTask>(`${TASKS_BASE}/${id}`);

export const createTask = (input: {
  name: string;
  description: string;
  service: string;
  trigger_kind: TaskTriggerKind;
  trigger_expression: string;
  destination_kind: TaskDestinationKind;
  destination_target: string;
}) => api.post<ScheduledTask>(TASKS_BASE, input);

export const setTaskStatus = (id: string, status: TaskStatus) =>
  api.put<ScheduledTask>(`${TASKS_BASE}/${id}/status`, { status });

export const runTaskNow = (id: string) =>
  api.post<{ task: ScheduledTask; run: TaskRun }>(`${TASKS_BASE}/${id}/run`, {});

export const updateTaskDestinations = (id: string, destinations: TaskDestination[]) =>
  api.put<ScheduledTask>(`${TASKS_BASE}/${id}/destinations`, { destinations });

export const updateTaskPermissions = (id: string, permissions: { tool: string; override: ToolPermissionOverride }[]) =>
  api.put<ScheduledTask>(`${TASKS_BASE}/${id}/permissions`, { permissions });

export const getPublishedApps = () => api.get<PublishedAppsPayload>(APPS_BASE);

export const toggleAppPin = (id: string, pinned: boolean) =>
  api.put<PublishedApp>(`${APPS_BASE}/${id}/pin`, { pinned });

export const publishApp = (id: string, published: boolean) =>
  api.post<PublishedApp>(`${APPS_BASE}/${id}/publish`, { published });

export const rollbackAppVersion = (id: string, version: string) =>
  api.post<PublishedApp>(`${APPS_BASE}/${id}/rollback`, { version });

export const createAppFromTemplate = (templateId: string) =>
  api.post<PublishedApp>(`${APPS_BASE}/from-template`, { template_id: templateId });
