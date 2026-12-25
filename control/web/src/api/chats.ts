import { api } from "./client";
import type { Investigation } from "./investigations";

export interface Chat {
  id: string;
  created_at: string;
  escalated_investigation_id: string | null;
}

export const createChat = () => api.post<Chat>("/api/v1/chats");
export const getChat = (id: string) => api.get<Chat>(`/api/v1/chats/${id}`);
/** Deep Investigation and `/rca`. A second call returns the same investigation. */
export const escalateChat = (id: string, context: string) =>
  api.post<Investigation>(`/api/v1/chats/${id}/escalate`, { context });
