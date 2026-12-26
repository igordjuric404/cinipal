import { api } from "./client";

export interface PostmortemDraft {
  id: string;
  state: string;
  kind: string;
  body: string;
  version: number;
  versions: { version: number; body: string }[];
  section?: string;
}

export const requestPostmortem = (input: { description?: string; channel_url?: string }) =>
  api.post<PostmortemDraft>("/api/v1/postmortems", input);

export const getPostmortem = (id: string) => api.get<PostmortemDraft>(`/api/v1/postmortems/${id}`);

export const editPostmortem = (id: string, instruction: string) =>
  api.post<PostmortemDraft>(`/api/v1/postmortems/${id}/edit`, { instruction });
