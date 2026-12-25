import type { Chat } from "../../api/chats";
import { db, nextId } from "../db";
import { find, notFound, route } from "../http";
import { startMockInvestigation } from "./investigations";

const RUN = { permission: "investigations.run" } as const;

function findOwn(owner: string, id: string | undefined) {
  const chat = find(db.chats, id, "chat");
  if (chat.owner !== owner) throw notFound("chat");
  return chat;
}

const toChat = ({ owner: _owner, ...chat }: (typeof db.chats)[number]): Chat => chat;

export const handlers = [
  route("post", "/api/v1/chats", { ...RUN, status: 201 }, ({ me }) => {
    const chat = { id: nextId("chat"), owner: me.id, created_at: new Date().toISOString(), escalated_investigation_id: null };
    db.chats.push(chat);
    return toChat(chat);
  }),
  route("get", "/api/v1/chats/:id", {}, ({ me, params }) => toChat(findOwn(me.id, params.id))),
  route("post", "/api/v1/chats/:id/escalate", RUN, async ({ me, params, body }) => {
    const chat = findOwn(me.id, params.id);
    if (chat.escalated_investigation_id) {
      return find(db.investigations, chat.escalated_investigation_id, "investigation");
    }
    const { context } = await body<{ context: string }>();
    const started = startMockInvestigation(me, context.trim() || "Deep investigation from a chat", "manual");
    chat.escalated_investigation_id = started.id;
    return started;
  }),
];
