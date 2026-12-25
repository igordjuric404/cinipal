import { api } from "../../api/client";

export type WorkerPlatform = "slack" | "teams" | "web";
export type WorkerStatus = "urgent" | "attention" | "stable" | "catch_up";

export interface WorkerInvestigationRef {
  id: string;
  title: string;
  status: "running" | "completed" | "escalated";
  startedAt: string;
  summary: string;
}

export interface WorkerParticipant {
  id: string;
  name: string;
  initials: string;
  role: string;
}

export interface WorkerUsage {
  runsUsed: number;
  runsLimit: number;
  tokensUsedK: number;
  tokensLimitK: number;
  periodLabel: string;
}

export interface WorkerImpact {
  mttrMinutes: number;
  mttrDeltaPct: number;
  alertsHandled: number;
  autoResolvedPct: number;
  hoursSaved: number;
  activeIncidents: number;
}

export interface WorkerTimelineEvent {
  id: string;
  timestamp: string;
  kind: "alert" | "investigation" | "hypothesis" | "action" | "resolved";
  title: string;
  detail: string;
  actor: string;
  investigationId?: string;
}

export interface WorkerAlertItem {
  id: string;
  name: string;
  severity: "critical" | "warning" | "info";
  state: "firing" | "acknowledged" | "resolved";
  triggeredAt: string;
  service: string;
  summary: string;
}

export interface ScratchpadCitation {
  id: string;
  label: string;
  title: string;
  source: string;
  snippet: string;
}

export interface ScratchpadHypothesis {
  id: string;
  title: string;
  confidence: number;
  status: "confirmed" | "investigating" | "ruled_out";
  notes: string;
  citations: ScratchpadCitation[];
}

export interface WorkerSparkline {
  label: string;
  unit: string;
  current: string;
  baseline: string;
  status: "normal" | "warn" | "critical";
  points: number[];
}

export interface WorkerScratchpad {
  updatedAt: string;
  statusSummary: string;
  hypotheses: ScratchpadHypothesis[];
  sparklines: WorkerSparkline[];
  notes: string;
}

export interface WorkerChannelMessage {
  id: string;
  author: string;
  initials: string;
  isBot?: boolean;
  timestamp: string;
  text: string;
  threadReplies?: number;
  reactions?: string[];
}

export interface WorkerPrivateMessage {
  id: string;
  role: "user" | "worker";
  text: string;
  timestamp: string;
  citations?: { id: string; label: string }[];
}

export interface WorkerSchedule {
  id: string;
  name: string;
  cron: string;
  cadenceLabel: string;
  enabled: boolean;
  lastRunAt: string;
  nextRunAt: string;
  prompt: string;
}

export interface WorkerDetail {
  id: string;
  name: string;
  platform: WorkerPlatform;
  channelName: string;
  description: string;
  status: WorkerStatus;
  pinned: boolean;
  services: string[];
  recentInvestigations: WorkerInvestigationRef[];
  participants: WorkerParticipant[];
  usage: WorkerUsage;
  impact: WorkerImpact;
  timeline: WorkerTimelineEvent[];
  alerts: WorkerAlertItem[];
  scratchpad: WorkerScratchpad;
  channelFeed: WorkerChannelMessage[];
  privateChat: WorkerPrivateMessage[];
  schedules: WorkerSchedule[];
  updatedAt: string;
}

export interface ScanCandidate {
  id: string;
  platform: WorkerPlatform;
  channelName: string;
  recommendedName: string;
  services: string[];
  alertsPerWeek: number;
  incidentsLast30d: number;
  confidence: number;
  reason: string;
  alreadyDeployed: boolean;
}

export interface AutoDeployRule {
  id: string;
  name: string;
  platform: WorkerPlatform | "all";
  channelPattern: string;
  minAlertsPerWeek: number;
  defaultRunsLimit: number;
  enabled: boolean;
  matchedChannels: number;
  updatedAt: string;
}

export interface WorkersConsoleResponse {
  items: WorkerDetail[];
  next_cursor: string | null;
  autoDeployRules: AutoDeployRule[];
  scanCandidates: ScanCandidate[];
}

export interface CreateWorkerInput {
  name: string;
  platform: WorkerPlatform;
  channelName: string;
  description: string;
  services: string[];
  runsLimit: number;
  initialSchedule?: string;
}

export interface UpdateWorkerInput {
  name?: string;
  description?: string;
  channelName?: string;
  status?: WorkerStatus;
  services?: string[];
  runsLimit?: number;
  scratchpadNotes?: string;
}

export interface BulkDeployItem {
  candidateId: string;
  name: string;
  runsLimit: number;
}

export interface CreateScheduleInput {
  name: string;
  cron: string;
  cadenceLabel: string;
  prompt: string;
}

export interface AutoDeployRuleInput {
  id?: string;
  name?: string;
  platform?: WorkerPlatform | "all";
  channelPattern?: string;
  minAlertsPerWeek?: number;
  defaultRunsLimit?: number;
  enabled?: boolean;
}

export const listWorkers = () => api.get<WorkersConsoleResponse>("/api/v1/workers");

export const getWorker = (id: string) => api.get<WorkerDetail>(`/api/v1/workers/${id}`);

export const createWorker = (input: CreateWorkerInput) => api.post<WorkerDetail>("/api/v1/workers", input);

export const bulkDeployWorkers = (items: BulkDeployItem[]) =>
  api.post<{ deployed: WorkerDetail[] }>("/api/v1/workers/bulk-deploy", { items });

export const updateWorker = (id: string, input: UpdateWorkerInput) =>
  api.put<WorkerDetail>(`/api/v1/workers/${id}`, input);

export const togglePinWorker = (id: string) => api.post<WorkerDetail>(`/api/v1/workers/${id}/pin`);

export const deleteWorker = (id: string) => api.post<{ deleted: boolean; id: string }>(`/api/v1/workers/${id}/delete`);

export const sendWorkerPrivateMessage = (id: string, text: string) =>
  api.post<WorkerDetail>(`/api/v1/workers/${id}/chat`, { text });

export const postWorkerChannelMessage = (id: string, text: string) =>
  api.post<WorkerDetail>(`/api/v1/workers/${id}/channel-message`, { text });

export const saveWorkerSchedule = (
  id: string,
  payload: { action: "create"; schedule: CreateScheduleInput } | { action: "toggle"; scheduleId: string },
) => api.post<WorkerDetail>(`/api/v1/workers/${id}/schedules`, payload);

export const runWorkspaceScan = (platforms: WorkerPlatform[]) =>
  api.post<{ scannedAt: string; candidates: ScanCandidate[] }>("/api/v1/workers/scan", { platforms });

export const saveAutoDeployRule = (input: AutoDeployRuleInput) =>
  api.post<{ rules: AutoDeployRule[] }>("/api/v1/workers/auto-deploy-rules", input);
