import { api, type Page } from "../../api/client";
import type { KnowledgeFile, KnowledgeSource, MemoryProposal } from "../../api/knowledge";

export type AlertRuleOption = {
  id: string;
  name: string;
  service: string;
  severity: "critical" | "warning";
};

export interface KnowledgeFileDetail extends KnowledgeFile {
  content: string;
  linked_alert_rules: string[];
}

export interface CreateKnowledgeFileInput {
  path: string;
  kind: KnowledgeFile["kind"];
  title: string;
  content: string;
  linked_alert_rules?: string[];
}

export interface UpdateKnowledgeFileInput {
  title?: string;
  path?: string;
  kind?: KnowledgeFile["kind"];
  content?: string;
  linked_alert_rules?: string[];
}

export interface DiffLine {
  type: "context" | "add" | "remove";
  old_line: number | null;
  new_line: number | null;
  text: string;
}

export interface ProposalDiff {
  target_path: string;
  additions: number;
  deletions: number;
  lines: DiffLine[];
}

export interface MemoryProposalWithDiff extends MemoryProposal {
  diff: ProposalDiff;
}

export interface GuidanceSuggestion {
  id: string;
  title: string;
  rationale: string;
  investigation_id: string;
  status: "pending" | "accepted" | "rejected";
  target_section: string;
  before_snippet: string;
  after_snippet: string;
  diff: ProposalDiff;
  created_at: string;
}

export interface GuidanceDocument {
  path: string;
  content: string;
  updated_at: string;
  updated_by: string;
  suggestions: GuidanceSuggestion[];
}

export interface DashboardGuidanceItem {
  id: string;
  name: string;
  provider: "grafana" | "datadog";
  url: string;
  service: string;
  summary: string;
  key_panels: string[];
  updated_at: string;
  updated_by: string;
}

export interface WikiComment {
  id: string;
  author: string;
  quote: string | null;
  body: string;
  created_at: string;
}

export interface WikiServicePage {
  id: string;
  service: string;
  title: string;
  tier: "edge" | "core" | "data" | "external";
  health: "healthy" | "degraded" | "critical";
  owner: string;
  auto_created: boolean;
  updated_at: string;
  summary: string;
  markdown: string;
  depends_on: string[];
  depended_by: string[];
  comments: WikiComment[];
}

export interface WikiTopologyNode {
  id: string;
  service: string;
  tier: WikiServicePage["tier"];
  health: WikiServicePage["health"];
  x: number;
  y: number;
}

export interface WikiTopologyEdge {
  from: string;
  to: string;
  protocol: string;
}

export interface WorldModelWiki {
  regeneration: {
    last_run_at: string;
    duration_seconds: number;
    pages_added: number;
    pages_updated: number;
    pages_removed: number;
    status: "up_to_date" | "running";
  };
  nodes: WikiTopologyNode[];
  edges: WikiTopologyEdge[];
  pages: WikiServicePage[];
}

export interface SkillItem {
  id: string;
  name: string;
  slug: string;
  description: string;
  source: "custom" | "template" | "github";
  source_url: string | null;
  tags: string[];
  instructions: string;
  invocations_30d: number;
  success_rate: number;
  updated_at: string;
  updated_by: string;
}

export interface SkillTemplate {
  id: string;
  name: string;
  slug: string;
  category: string;
  description: string;
  tags: string[];
  instructions: string;
}

export interface SkillHeatmapCell {
  skill_id: string;
  skill_name: string;
  day: string;
  count: number;
  success_rate: number;
}

export interface SkillsPayload {
  skills: SkillItem[];
  templates: SkillTemplate[];
  heatmap_days: string[];
  heatmap: SkillHeatmapCell[];
}

export interface KnowledgeSourceDetail extends KnowledgeSource {
  provider: "github" | "confluence" | "notion";
  available_folders: string[];
  folder_filters: string[];
  last_synced_at: string | null;
  sync_status: "synced" | "syncing" | "error" | "never";
  docs_indexed: number;
  sync_error: {
    code: string;
    message: string;
    failed_path: string | null;
    occurred_at: string;
  } | null;
}

const BASE = "/api/v1/knowledge";

export const listKnowledgeFilesDetail = () => api.get<Page<KnowledgeFileDetail>>(`${BASE}/files`);
export const listAlertRules = () => api.get<Page<AlertRuleOption>>(`${BASE}/alert-rules`);
export const createKnowledgeFile = (input: CreateKnowledgeFileInput) =>
  api.post<KnowledgeFileDetail>(`${BASE}/files`, input);
export const updateKnowledgeFile = (id: string, input: UpdateKnowledgeFileInput) =>
  api.put<KnowledgeFileDetail>(`${BASE}/files/${id}`, input);

export const listMemoryProposalsWithDiff = () => api.get<Page<MemoryProposalWithDiff>>(`${BASE}/proposals`);
export const reviewMemoryProposalWithDiff = (id: string, decision: "approve" | "reject") =>
  api.post<MemoryProposalWithDiff>(`${BASE}/proposals/${id}/${decision}`);

export const getGuidanceDocument = () => api.get<GuidanceDocument>(`${BASE}/guidance`);
export const updateGuidanceDocument = (content: string) => api.put<GuidanceDocument>(`${BASE}/guidance`, { content });
export const reviewGuidanceSuggestion = (id: string, decision: "accept" | "reject") =>
  api.post<GuidanceDocument>(`${BASE}/guidance/suggestions/${id}/${decision}`);

export const listDashboardGuidance = () => api.get<Page<DashboardGuidanceItem>>(`${BASE}/dashboards`);
export const addDashboardGuidance = (input: {
  name: string;
  provider: "grafana" | "datadog";
  url: string;
  service: string;
}) => api.post<DashboardGuidanceItem>(`${BASE}/dashboards`, input);
export const updateDashboardGuidance = (id: string, input: { summary: string; key_panels?: string[] }) =>
  api.put<DashboardGuidanceItem>(`${BASE}/dashboards/${id}`, input);

export const getWorldModelWiki = () => api.get<WorldModelWiki>(`${BASE}/world`);
export const regenerateWorldModelWiki = () => api.post<WorldModelWiki>(`${BASE}/world/regenerate`);
export const addWikiComment = (pageId: string, input: { body: string; quote?: string | null }) =>
  api.post<WikiComment>(`${BASE}/world/${pageId}/comments`, input);

export const getSkillsData = () => api.get<SkillsPayload>(`${BASE}/skills`);
export const createSkill = (input: {
  name: string;
  description: string;
  tags: string[];
  instructions: string;
  source?: "custom" | "template";
}) => api.post<SkillItem>(`${BASE}/skills`, input);
export const updateSkill = (
  id: string,
  input: { name: string; description: string; tags: string[]; instructions: string },
) => api.put<SkillItem>(`${BASE}/skills/${id}`, input);
export const importSkillFromGitHub = (url: string) => api.post<SkillItem>(`${BASE}/skills/import`, { url });

export const listKnowledgeSourcesDetail = () => api.get<Page<KnowledgeSourceDetail>>(`${BASE}/sources`);
export const updateKnowledgeSourceDetail = (
  id: string,
  input: { enabled?: boolean; folder_filters?: string[] },
) => api.put<KnowledgeSourceDetail>(`${BASE}/sources/${id}`, input);
export const syncKnowledgeSource = (id: string) => api.post<KnowledgeSourceDetail>(`${BASE}/sources/${id}/sync`);
