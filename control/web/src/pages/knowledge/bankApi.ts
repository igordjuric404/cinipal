import { api, type Page } from "../../api/client";

export interface WikiDocument {
  id: string;
  path: string;
  kind: string;
  title: string;
  summary: string;
  updated_at: string | null;
  source: string | null;
}

export interface WikiDocumentDetail extends WikiDocument {
  content: string;
  read_only: boolean;
}

export interface MemoryRow {
  id: string;
  title: string;
  text: string;
  path: string;
  status: "pending" | "approved" | "rejected";
  state: string;
  investigation_id: string | null;
  related_investigation: { id: string; href: string } | null;
  decided_by: string | null;
  created_at: string | null;
  published_at: string | null;
}

export interface UploadRow {
  id: string;
  path: string;
  kind: string;
  title: string;
  summary: string;
  status: string | null;
  updated_at: string | null;
  source: string | null;
}

const BASE = "/api/v1/knowledge";

const wikiPath = (id: string) => id.split("/").map(encodeURIComponent).join("/");

export const listWikiDocuments = () => api.get<Page<WikiDocument>>(`${BASE}/pages`);
export const getWikiDocument = (id: string) => api.get<WikiDocumentDetail>(`${BASE}/pages/${wikiPath(id)}`);
export const listMemories = () => api.get<Page<MemoryRow>>(`${BASE}/memories`);
export const decideMemory = (id: string, action: "approve" | "reject") =>
  api.post<MemoryRow>(`${BASE}/memories/${id}/${action}`);
export const listUploads = () => api.get<Page<UploadRow>>(`${BASE}/uploads`);

export async function downloadMemory(id: string, fallbackName: string): Promise<void> {
  const response = await fetch(`${BASE}/memories/${id}/download`, { credentials: "same-origin" });
  if (!response.ok) {
    throw new Error("Download failed.");
  }
  const blob = await response.blob();
  const header = response.headers.get("Content-Disposition") ?? "";
  const match = /filename="([^"]+)"/.exec(header);
  const filename = match?.[1] ?? fallbackName.split("/").pop() ?? "memory.md";
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
