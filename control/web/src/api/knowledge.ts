import { api, type Page } from "./client";

export interface KnowledgeFile {
  id: string;
  path: string;
  kind: "service" | "runbook" | "incident";
  title: string;
  updated_at: string;
  updated_by: string;
}

export interface MemoryProposal {
  id: string;
  text: string;
  investigation_id: string;
  status: "pending" | "approved" | "rejected";
  reviewed_by: { id: string; email: string } | null;
  created_at: string;
}

export interface KnowledgeSource {
  id: string;
  name: string;
  enabled: boolean;
}

export const listKnowledgeFiles = () => api.get<Page<KnowledgeFile>>("/api/v1/knowledge/files");
export const listMemoryProposals = () => api.get<Page<MemoryProposal>>("/api/v1/knowledge/proposals");
export const reviewMemoryProposal = (id: string, decision: "approve" | "reject") =>
  api.post<MemoryProposal>(`/api/v1/knowledge/proposals/${id}/${decision}`);
export const listKnowledgeSources = () => api.get<Page<KnowledgeSource>>("/api/v1/knowledge/sources");
export const setKnowledgeSource = (id: string, enabled: boolean) =>
  api.put<KnowledgeSource>(`/api/v1/knowledge/sources/${id}`, { enabled });
