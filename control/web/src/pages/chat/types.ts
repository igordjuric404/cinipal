import { api, type Page } from "../../api/client";
import type { Chat } from "../../api/chats";

export interface SparklineMetric {
  label: string;
  unit: string;
  current: string;
  baseline: string;
  status: "normal" | "warn" | "critical";
  points: number[];
}

export interface ChatCitation {
  id: string;
  label: string;
  title: string;
}

export interface ChatAttachment {
  name: string;
  dataUrl: string;
}

export interface RichChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  created_at: string;
  depth?: "default" | "lightning";
  attachment?: ChatAttachment;
  sparklines?: SparklineMetric[];
  citations?: ChatCitation[];
  investigationId?: string;
  investigationTitle?: string;
}

export interface RichChatDetail extends Chat {
  title: string;
  pinned: boolean;
  starred: boolean;
  owner_scope: "me" | "org";
  updated_at: string;
  messages: RichChatMessage[];
}

export interface SendMessageResult {
  chat: RichChatDetail;
  userMessage: RichChatMessage;
  assistantMessage: RichChatMessage;
}

export const listRichChats = () => api.get<Page<RichChatDetail>>("/api/v1/chats");

export const getRichChat = (id: string) => api.get<RichChatDetail>(`/api/v1/chats/${id}`);

export const updateRichChat = (
  id: string,
  patch: Partial<Pick<RichChatDetail, "title" | "pinned" | "starred" | "owner_scope">>,
) => api.put<RichChatDetail>(`/api/v1/chats/${id}`, patch);

export const sendChatMessage = (
  id: string,
  payload: { text: string; depth?: "default" | "lightning"; attachment?: ChatAttachment },
) => api.post<SendMessageResult>(`/api/v1/chats/${id}/messages`, payload);
