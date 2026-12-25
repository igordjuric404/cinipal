import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link, Outlet, useNavigate, useParams } from "react-router";
import { type Chat, createChat, escalateChat, getChat } from "../../api/chats";
import { ApiError } from "../../api/client";
import type { PageModule } from "../../app/pages";
import { can, useMe } from "../../auth/session";
import { PageHeader } from "../../ui/PageHeader";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import "./chat.css";

interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  investigationId?: string;
  investigationTitle?: string;
}

const RCA_COMMAND_RE = /^\/rca(?:\s+(.*))?$/i;

const threadStore = new Map<string, ChatMessage[]>();
let nextMessageId = 1;

function makeMessage(
  role: ChatMessage["role"],
  text: string,
  extra: Pick<ChatMessage, "investigationId" | "investigationTitle"> = {},
): ChatMessage {
  return { id: nextMessageId++, role, text, ...extra };
}

function buildContext(messages: ChatMessage[], extra?: string): string {
  const userLines = messages
    .filter((msg) => msg.role === "user" && !RCA_COMMAND_RE.test(msg.text.trim()))
    .map((msg) => msg.text.trim())
    .filter(Boolean);
  if (extra?.trim()) userLines.push(extra.trim());
  return userLines.join("\n") || "Deep investigation from chat";
}

function ChatPage() {
  const { id: routeId } = useParams<{ id: string }>();
  const me = useMe();
  const canRun = can(me, "investigations.run");
  const client = useQueryClient();
  const navigate = useNavigate();

  const [localChat, setLocalChat] = useState<Chat | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>(() => (routeId ? (threadStore.get(routeId) ?? []) : []));
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const escalatingRef = useRef(false);
  const sendingRef = useRef(false);

  const chatQuery = useQuery({
    queryKey: ["chat", routeId],
    queryFn: () => getChat(routeId!),
    enabled: Boolean(routeId),
  });

  useEffect(() => {
    if (routeId) {
      setMessages(threadStore.get(routeId) ?? []);
    } else {
      setLocalChat(null);
      setMessages([]);
    }
    setError(null);
  }, [routeId]);

  useEffect(() => {
    if (chatQuery.data) {
      setLocalChat(chatQuery.data);
    }
  }, [chatQuery.data]);

  const chat = localChat ?? chatQuery.data ?? null;
  const escalatedId = chat?.escalated_investigation_id ?? null;

  const commitMessages = (chatId: string | null, next: ChatMessage[]) => {
    if (chatId) threadStore.set(chatId, next);
    setMessages(next);
  };

  const ensureChat = async (): Promise<Chat> => {
    if (chat) return chat;
    const created = await createChat();
    setLocalChat(created);
    client.setQueryData(["chat", created.id], created);
    return created;
  };

  const runEscalation = async (contextOverride?: string, baseMessages = messages) => {
    if (!canRun || escalatingRef.current) return;

    if (escalatedId) {
      const alreadyLinked = [
        ...baseMessages,
        makeMessage("assistant", "This chat is already escalated to an investigation.", {
          investigationId: escalatedId,
        }),
      ];
      commitMessages(chat?.id ?? null, alreadyLinked);
      return;
    }

    escalatingRef.current = true;
    setBusy(true);
    setError(null);

    try {
      const ensured = await ensureChat();
      const context = buildContext(baseMessages, contextOverride);
      const started = await escalateChat(ensured.id, context);
      const updated: Chat = { ...ensured, escalated_investigation_id: started.id };
      setLocalChat(updated);
      client.setQueryData(["chat", updated.id], updated);
      void client.invalidateQueries({ queryKey: ["investigations"] });

      const nextMessages = [
        ...baseMessages,
        makeMessage("assistant", `Escalated this chat to a Deep Investigation: ${started.title}`, {
          investigationId: started.id,
          investigationTitle: started.title,
        }),
      ];
      commitMessages(updated.id, nextMessages);
      if (!routeId) {
        navigate(`/chat/${updated.id}`, { replace: true });
      }
    } catch (err) {
      setError(err);
    } finally {
      escalatingRef.current = false;
      setBusy(false);
    }
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = input.trim();
    if (!canRun || !trimmed || sendingRef.current || busy) return;

    const rcaMatch = RCA_COMMAND_RE.exec(trimmed);
    setInput("");
    setError(null);

    const userMsg = makeMessage("user", trimmed);
    const withUser = [...messages, userMsg];

    if (rcaMatch) {
      commitMessages(chat?.id ?? null, withUser);
      await runEscalation(rcaMatch[1], withUser);
      return;
    }

    sendingRef.current = true;
    setBusy(true);
    try {
      const ensured = await ensureChat();
      const nextMessages = [
        ...withUser,
        makeMessage(
          "assistant",
          "Noted. Click Deep Investigation or type /rca to escalate this chat into an investigation.",
        ),
      ];
      commitMessages(ensured.id, nextMessages);
      if (!routeId) {
        navigate(`/chat/${ensured.id}`, { replace: true });
      }
    } catch (err) {
      setError(err);
    } finally {
      sendingRef.current = false;
      setBusy(false);
    }
  };

  if (routeId && chatQuery.isPending && !localChat) {
    return <Loading label="Loading chat" />;
  }

  if (routeId && chatQuery.isError && !localChat) {
    if (chatQuery.error instanceof ApiError && chatQuery.error.status === 404) {
      return (
        <EmptyState title="Chat not found">
          This chat does not exist or you do not have access to it. <Link to="/chat">Start a new chat</Link> or{" "}
          <Link to="/investigations">back to Investigations</Link>.
        </EmptyState>
      );
    }
    return <ErrorNotice error={chatQuery.error} onRetry={() => void chatQuery.refetch()} />;
  }

  return (
    <div className="chat-page">
      <div className="chat-nav">
        <Link to="/investigations" className="chat-back-link">
          ← Investigations
        </Link>
      </div>

      <PageHeader
        title="Chat"
        actions={
          <div className="chat-header-actions">
            {chat && canRun && (
              <button
                type="button"
                className="button"
                disabled={busy}
                onClick={() => {
                  setLocalChat(null);
                  setMessages([]);
                  setInput("");
                  setError(null);
                  navigate("/chat");
                }}
              >
                New chat
              </button>
            )}
            <button
              type="button"
              className="button primary"
              disabled={!canRun || busy}
              onClick={() => void runEscalation()}
            >
              {busy && escalatingRef.current ? "Starting…" : "Deep Investigation"}
            </button>
          </div>
        }
      />

      {escalatedId && (
        <div className="chat-escalation-banner" role="status">
          <p>
            This chat is linked to Deep Investigation <code>{escalatedId}</code>.
          </p>
          <Link
            to={`/investigations/${escalatedId}`}
            state={chat ? { fromChatId: chat.id } : undefined}
            className="button"
          >
            Open investigation
          </Link>
        </div>
      )}

      {!canRun && (
        <p className="muted chat-disabled-note">
          You do not have permission to start a chat or Deep Investigation.
        </p>
      )}

      <section className="chat-panel" aria-label="Chat conversation">
        {messages.length === 0 ? (
          <div className="chat-empty">
            <p className="muted">
              Ask a quick question, paste context, or type <code>/rca</code> to escalate into a Deep Investigation.
            </p>
          </div>
        ) : (
          <ol className="chat-messages">
            {messages.map((msg) => (
              <li key={msg.id} className={`chat-message chat-message-${msg.role}`}>
                <span className="chat-role">{msg.role === "user" ? "You" : "Cinipal"}</span>
                <p className="chat-text">{msg.text}</p>
                {msg.investigationId && (
                  <Link
                    to={`/investigations/${msg.investigationId}`}
                    state={chat ? { fromChatId: chat.id } : undefined}
                    className="chat-inv-link"
                  >
                    Open investigation ({msg.investigationId}) →
                  </Link>
                )}
              </li>
            ))}
          </ol>
        )}

        {Boolean(error) && <ErrorNotice error={error} />}

        <form className="chat-input-form" onSubmit={(event) => void handleSubmit(event)} noValidate>
          <label htmlFor="chat-message-input" className="sr-only">
            Chat message
          </label>
          <input
            id="chat-message-input"
            type="text"
            className="chat-input"
            value={input}
            placeholder="Write a message or type /rca to escalate…"
            disabled={!canRun || busy}
            onChange={(event) => setInput(event.target.value)}
          />
          <button type="submit" className="button primary" disabled={!canRun || busy || !input.trim()}>
            Send
          </button>
        </form>
      </section>
    </div>
  );
}

export const page: PageModule = {
  title: "Chat",
  path: "chat",
  navOrder: null,
  element: <Outlet />,
  children: [
    { index: true, element: <ChatPage /> },
    { path: ":id", element: <ChatPage /> },
  ],
};
