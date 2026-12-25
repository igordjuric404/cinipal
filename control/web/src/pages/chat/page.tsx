import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  type ChangeEvent,
  type ClipboardEvent,
  type FormEvent,
  type KeyboardEvent,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Link, Outlet, useLocation, useNavigate, useParams } from "react-router";
import { createChat, escalateChat } from "../../api/chats";
import { ApiError } from "../../api/client";
import type { PageModule } from "../../app/pages";
import { useFormatTime } from "../../app/time";
import { addSavedKnowledgeNote, addWorkspaceTask } from "../../app/workspaceStore";
import { can, useMe } from "../../auth/session";
import { EmptyState, ErrorNotice, Loading } from "../../ui/states";
import { createKnowledgeFile } from "../knowledge/api";
import { createTask } from "../tasks/api";
import { ChatMarkdown } from "./ChatMarkdown";
import {
  type ChatAttachment,
  getRichChat,
  listRichChats,
  type RichChatDetail,
  type RichChatMessage,
  sendChatMessage,
  updateRichChat,
} from "./types";
import "./chat.css";

const RCA_COMMAND_RE = /^\/rca(?:\s+(.*))?$/i;

interface SkillItem {
  command: string;
  description: string;
}

const SLASH_SKILLS: SkillItem[] = [
  { command: "/rca", description: "Escalate thread into a full Deep Investigation" },
  { command: "/metrics", description: "Query Prometheus metrics and render sparklines" },
  { command: "/logs", description: "Search Loki error logs and group signatures" },
  { command: "/deploy", description: "Correlate recent deployments and config diffs" },
  { command: "/runbook", description: "Find matching runbooks and remediation steps" },
  { command: "/summarize", description: "Summarize timeline, hypotheses, and next steps" },
];

interface MentionItem {
  handle: string;
  kind: "service" | "dashboard";
  label: string;
}

const MENTIONS: MentionItem[] = [
  { handle: "@orders-sync", kind: "service", label: "Order sync worker & price cache" },
  { handle: "@payment-webhook", kind: "service", label: "Payment callback receiver" },
  { handle: "@checkout-api", kind: "service", label: "Checkout API gateway" },
  { handle: "@grafana/orders-overview", kind: "dashboard", label: "Grafana · Orders queue & latency" },
  { handle: "@grafana/payments-slo", kind: "dashboard", label: "Grafana · Payments webhook SLO" },
  { handle: "@loki/prod-errors", kind: "dashboard", label: "Loki · Production error stream" },
];

type ListTab = "recent" | "pinned" | "starred";

interface HomeNavState {
  initialPrompt?: string;
  depth?: "default" | "lightning";
}

function buildContext(messages: RichChatMessage[], extra?: string): string {
  const userLines = messages
    .filter((msg) => msg.role === "user" && !RCA_COMMAND_RE.test(msg.text.trim()))
    .map((msg) => msg.text.trim())
    .filter(Boolean);
  if (extra?.trim()) userLines.push(extra.trim());
  return userLines.join("\n") || "Deep investigation from chat";
}

function firstLineTitle(text: string): string {
  const first = text
    .split("\n")
    .map((line) => line.replace(/^#+\s*/, "").replace(/[*`]/g, "").trim())
    .find(Boolean);
  if (!first) return "Follow up on Cinipal finding";
  return first.length > 72 ? `${first.slice(0, 71).trimEnd()}…` : first;
}

function readImageFile(file: File): Promise<ChatAttachment> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      resolve({
        name: file.name || "pasted-image.png",
        dataUrl: typeof reader.result === "string" ? reader.result : "",
      });
    };
    reader.onerror = () => reject(new Error("Could not read image file."));
    reader.readAsDataURL(file);
  });
}

const CHAT_CREATED_TASKS_KEY = "cinipal.chat.createdTasks.v1";
const CHAT_SAVED_KNOWLEDGE_KEY = "cinipal.chat.savedKnowledge.v1";

function loadSessionRecord(key: string): Record<string, string> {
  if (import.meta.env.MODE === "test" || typeof window === "undefined") return {};
  try {
    const raw = window.sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as Record<string, string>) : {};
  } catch {
    return {};
  }
}

function saveSessionRecord(key: string, value: Record<string, string>): void {
  if (import.meta.env.MODE === "test" || typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage errors.
  }
}

function ChatPage() {
  const { id: routeId } = useParams<{ id: string }>();
  const location = useLocation();
  const me = useMe();
  const canRun = can(me, "investigations.run");
  const client = useQueryClient();
  const navigate = useNavigate();
  const formatTime = useFormatTime();

  const [localChat, setLocalChat] = useState<RichChatDetail | null>(null);
  const [messages, setMessages] = useState<RichChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [attachment, setAttachment] = useState<ChatAttachment | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  // List rail state
  const [listTab, setListTab] = useState<ListTab>("recent");
  const [search, setSearch] = useState("");

  // Thread header state
  const [renaming, setRenaming] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");
  const [copiedLink, setCopiedLink] = useState(false);

  // Per-message action feedback
  const [taskCreatedIds, setTaskCreatedIds] = useState<Record<string, string>>(() =>
    loadSessionRecord(CHAT_CREATED_TASKS_KEY),
  );
  const [knowledgeSavedIds, setKnowledgeSavedIds] = useState<Record<string, string>>(() =>
    loadSessionRecord(CHAT_SAVED_KNOWLEDGE_KEY),
  );
  const [creatingTaskIds, setCreatingTaskIds] = useState<Record<string, boolean>>({});
  const [savingKnowledgeIds, setSavingKnowledgeIds] = useState<Record<string, boolean>>({});

  // Autocomplete state
  const [activeIndex, setActiveIndex] = useState(0);

  const escalatingRef = useRef(false);
  const sendingRef = useRef(false);
  const initialPromptHandledRef = useRef(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const chatsListQuery = useQuery({
    queryKey: ["chats", "list"],
    queryFn: async () => (await listRichChats()).items,
  });

  const chatQuery = useQuery({
    queryKey: ["chat", routeId],
    queryFn: () => getRichChat(routeId!),
    enabled: Boolean(routeId),
  });

  useEffect(() => {
    if (!routeId) {
      setLocalChat(null);
      setMessages([]);
      setRenaming(false);
    }
    setError(null);
    setCopiedLink(false);
  }, [routeId]);

  useEffect(() => {
    if (chatQuery.data) {
      setLocalChat(chatQuery.data);
      setMessages(chatQuery.data.messages ?? []);
    }
  }, [chatQuery.data]);

  const chat = localChat ?? chatQuery.data ?? null;
  const escalatedId = chat?.escalated_investigation_id ?? null;

  const syncChatCache = (updated: RichChatDetail) => {
    setLocalChat(updated);
    setMessages(updated.messages ?? []);
    client.setQueryData(["chat", updated.id], updated);
    void client.invalidateQueries({ queryKey: ["chats", "list"] });
  };

  const ensureChat = async (): Promise<RichChatDetail> => {
    if (chat) return chat;
    const created = (await createChat()) as Partial<RichChatDetail> & { id: string; created_at: string; escalated_investigation_id: string | null };
    const normalized: RichChatDetail = {
      id: created.id,
      created_at: created.created_at,
      escalated_investigation_id: created.escalated_investigation_id,
      title: created.title ?? "New chat",
      pinned: created.pinned ?? false,
      starred: created.starred ?? false,
      owner_scope: created.owner_scope ?? "me",
      updated_at: created.updated_at ?? created.created_at,
      messages: created.messages ?? [],
    };
    syncChatCache(normalized);
    return normalized;
  };

  const runEscalation = async (contextOverride?: string, baseMessages = messages) => {
    if (!canRun || escalatingRef.current) return;

    if (escalatedId) {
      const alreadyMsg: RichChatMessage = {
        id: `local-${Date.now()}`,
        role: "assistant",
        text: "This chat is already escalated to an investigation.",
        created_at: new Date().toISOString(),
        investigationId: escalatedId,
      };
      setMessages([...baseMessages, alreadyMsg]);
      return;
    }

    escalatingRef.current = true;
    setBusy(true);
    setError(null);

    try {
      const ensured = await ensureChat();
      const context = buildContext(baseMessages, contextOverride);
      const started = await escalateChat(ensured.id, context);
      const escalationMsg: RichChatMessage = {
        id: `esc-${Date.now()}`,
        role: "assistant",
        text: `Escalated this chat to a Deep Investigation: ${started.title}`,
        created_at: new Date().toISOString(),
        investigationId: started.id,
        investigationTitle: started.title,
      };
      const updated: RichChatDetail = {
        ...ensured,
        escalated_investigation_id: started.id,
        updated_at: escalationMsg.created_at,
        messages: [...baseMessages, escalationMsg],
      };
      syncChatCache(updated);
      void client.invalidateQueries({ queryKey: ["investigations"] });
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

  const sendText = async (
    rawText: string,
    options: { depth?: "default" | "lightning"; fileAttachment?: ChatAttachment | null } = {},
  ) => {
    const trimmed = rawText.trim();
    const attached = options.fileAttachment ?? null;
    if (!canRun || (!trimmed && !attached) || sendingRef.current || busy) return;

    const rcaMatch = trimmed ? RCA_COMMAND_RE.exec(trimmed) : null;
    setInput("");
    setAttachment(null);
    setError(null);

    if (rcaMatch) {
      const userMsg: RichChatMessage = {
        id: `usr-${Date.now()}`,
        role: "user",
        text: trimmed,
        created_at: new Date().toISOString(),
      };
      const withUser = [...messages, userMsg];
      setMessages(withUser);
      await runEscalation(rcaMatch[1], withUser);
      return;
    }

    sendingRef.current = true;
    setBusy(true);
    try {
      const ensured = await ensureChat();
      const result = await sendChatMessage(ensured.id, {
        text: trimmed,
        depth: options.depth,
        attachment: attached ?? undefined,
      });
      syncChatCache(result.chat);
      if (!routeId) {
        navigate(`/chat/${result.chat.id}`, { replace: true });
      }
    } catch (err) {
      setError(err);
    } finally {
      sendingRef.current = false;
      setBusy(false);
    }
  };

  // Auto-send prompt navigated from Home page composer
  useEffect(() => {
    const state = location.state as HomeNavState | null;
    if (state?.initialPrompt && !routeId && canRun && !initialPromptHandledRef.current) {
      initialPromptHandledRef.current = true;
      void sendText(state.initialPrompt, { depth: state.depth });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.state, routeId, canRun]);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void sendText(input, { fileAttachment: attachment });
  };

  const handlePatchChat = async (
    targetId: string,
    patch: Partial<Pick<RichChatDetail, "title" | "pinned" | "starred" | "owner_scope">>,
  ) => {
    try {
      const updated = await updateRichChat(targetId, patch);
      if (chat?.id === targetId) {
        syncChatCache(updated);
      } else {
        client.setQueryData(["chat", targetId], updated);
        void client.invalidateQueries({ queryKey: ["chats", "list"] });
      }
    } catch (err) {
      setError(err);
    }
  };

  const handleCommitRename = async () => {
    if (!chat) return;
    const trimmed = titleDraft.trim();
    setRenaming(false);
    if (!trimmed || trimmed === chat.title) return;
    await handlePatchChat(chat.id, { title: trimmed });
  };

  const handleCopyShareLink = async () => {
    if (!chat) return;
    const url = `${window.location.origin}/chat/${chat.id}`;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(url);
      }
    } catch {
      // Clipboard may be restricted in headless/test contexts.
    }
    setCopiedLink(true);
    window.setTimeout(() => setCopiedLink(false), 2000);
  };

  const handleFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      const loaded = await readImageFile(file);
      setAttachment(loaded);
    } catch (err) {
      setError(err);
    }
  };

  const handlePaste = async (event: ClipboardEvent<HTMLInputElement>) => {
    const items = Array.from(event.clipboardData?.items ?? []);
    const imgItem = items.find((item) => item.type.startsWith("image/"));
    if (!imgItem) return;
    const file = imgItem.getAsFile();
    if (!file) return;
    event.preventDefault();
    try {
      const loaded = await readImageFile(file);
      setAttachment(loaded);
    } catch (err) {
      setError(err);
    }
  };

  // Detect `/` slash skills menu or `@` mention menu at the end of input
  const slashMatch = /(?:^|\s)(\/[a-z0-9_-]*)$/i.exec(input);
  const mentionMatch = !slashMatch ? /(?:^|\s)(@[a-z0-9_/-]*)$/i.exec(input) : null;

  const filteredSkills = useMemo(() => {
    if (!slashMatch) return [];
    const query = slashMatch[1]!.toLowerCase();
    return SLASH_SKILLS.filter((skill) => skill.command.startsWith(query));
  }, [slashMatch]);

  const filteredMentions = useMemo(() => {
    if (!mentionMatch) return [];
    const query = mentionMatch[1]!.toLowerCase();
    return MENTIONS.filter(
      (item) => item.handle.toLowerCase().includes(query) || item.label.toLowerCase().includes(query.slice(1)),
    );
  }, [mentionMatch]);

  const menuKind: "slash" | "mention" | null =
    filteredSkills.length > 0 ? "slash" : filteredMentions.length > 0 ? "mention" : null;
  const menuCount = menuKind === "slash" ? filteredSkills.length : filteredMentions.length;

  useEffect(() => {
    setActiveIndex(0);
  }, [menuKind, input]);

  const applySlashSkill = (command: string) => {
    if (!slashMatch) return;
    const token = slashMatch[1]!;
    const next = `${input.slice(0, input.length - token.length)}${command} `;
    setInput(next);
    inputRef.current?.focus();
  };

  const applyMention = (handle: string) => {
    if (!mentionMatch) return;
    const token = mentionMatch[1]!;
    const next = `${input.slice(0, input.length - token.length)}${handle} `;
    setInput(next);
    inputRef.current?.focus();
  };

  const handleInputKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (!menuKind || menuCount === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((idx) => (idx + 1) % menuCount);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((idx) => (idx - 1 + menuCount) % menuCount);
    } else if (event.key === "Tab") {
      event.preventDefault();
      if (menuKind === "slash") applySlashSkill(filteredSkills[activeIndex]!.command);
      else applyMention(filteredMentions[activeIndex]!.handle);
    } else if (event.key === "Escape") {
      setInput((prev) => prev.replace(/(?:\/|@)[a-z0-9_/-]*$/i, ""));
    }
  };

  const filteredChats = useMemo(() => {
    const allItems = chatsListQuery.data ?? [];
    const byTab =
      listTab === "pinned"
        ? allItems.filter((c) => c.pinned)
        : listTab === "starred"
          ? allItems.filter((c) => c.starred)
          : allItems;
    const q = search.trim().toLowerCase();
    if (!q) return byTab;
    return byTab.filter((c) => c.title.toLowerCase().includes(q));
  }, [chatsListQuery.data, listTab, search]);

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
    <div className="chat-layout">
      <aside className="chat-rail" aria-label="Chat threads">
        <div className="chat-rail-head">
          <h1>Chat</h1>
          <button
            type="button"
            className="button primary chat-new-btn"
            disabled={!canRun || busy}
            onClick={() => {
              setLocalChat(null);
              setMessages([]);
              setInput("");
              setAttachment(null);
              setError(null);
              setRenaming(false);
              navigate("/chat");
            }}
          >
            + New chat
          </button>
        </div>

        <label htmlFor="chat-search-input" className="sr-only">
          Filter chats
        </label>
        <input
          id="chat-search-input"
          type="search"
          className="chat-search-input"
          value={search}
          placeholder="Search threads…"
          onChange={(event) => setSearch(event.target.value)}
        />

        <div className="chat-rail-tabs" role="tablist" aria-label="Chat list filter">
          {(["recent", "pinned", "starred"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              role="tab"
              aria-selected={listTab === tab}
              className={`chat-rail-tab ${listTab === tab ? "active" : ""}`}
              onClick={() => setListTab(tab)}
            >
              {tab === "recent" ? "Recent" : tab === "pinned" ? "Pinned" : "Starred"}
            </button>
          ))}
        </div>

        <ul className="chat-thread-list">
          {filteredChats.length === 0 ? (
            <li className="chat-thread-empty muted">
              {listTab === "recent"
                ? "No chats yet. Ask a question to start."
                : listTab === "pinned"
                  ? "No pinned chats."
                  : "No starred chats."}
            </li>
          ) : (
            filteredChats.map((item) => (
              <li
                key={item.id}
                className={`chat-thread-row ${chat?.id === item.id ? "is-active" : ""}`}
              >
                <Link to={`/chat/${item.id}`} className="chat-thread-link">
                  <span className="chat-thread-title">{item.title}</span>
                  <span className="chat-thread-meta">
                    <time dateTime={item.updated_at}>{formatTime(item.updated_at)}</time>
                    {item.owner_scope === "org" && <span className="chat-owner-pill">Org</span>}
                    {item.escalated_investigation_id && <span className="chat-rca-pill">RCA</span>}
                  </span>
                </Link>
                <div className="chat-thread-flags">
                  <button
                    type="button"
                    className={`chat-icon-btn ${item.pinned ? "is-on" : ""}`}
                    aria-label={item.pinned ? `Unpin ${item.title}` : `Pin ${item.title}`}
                    title={item.pinned ? "Unpin" : "Pin"}
                    onClick={() => void handlePatchChat(item.id, { pinned: !item.pinned })}
                  >
                    📌
                  </button>
                  <button
                    type="button"
                    className={`chat-icon-btn ${item.starred ? "is-on" : ""}`}
                    aria-label={item.starred ? `Unstar ${item.title}` : `Star ${item.title}`}
                    title={item.starred ? "Unstar" : "Star"}
                    onClick={() => void handlePatchChat(item.id, { starred: !item.starred })}
                  >
                    {item.starred ? "★" : "☆"}
                  </button>
                </div>
              </li>
            ))
          )}
        </ul>
      </aside>

      <div className="chat-main">
        <div className="chat-topbar">
          <div className="chat-title-wrap">
            {chat ? (
              renaming ? (
                <form
                  className="chat-rename-form"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void handleCommitRename();
                  }}
                >
                  <label htmlFor="chat-title-input" className="sr-only">
                    Chat title
                  </label>
                  <input
                    id="chat-title-input"
                    type="text"
                    className="chat-rename-input"
                    value={titleDraft}
                    autoFocus
                    onChange={(event) => setTitleDraft(event.target.value)}
                    onBlur={() => void handleCommitRename()}
                    onKeyDown={(event) => {
                      if (event.key === "Escape") {
                        setRenaming(false);
                        setTitleDraft(chat.title);
                      }
                    }}
                  />
                </form>
              ) : (
                <div className="chat-title-display">
                  <h2 className="chat-thread-heading">{chat.title}</h2>
                  {canRun && (
                    <button
                      type="button"
                      className="chat-rename-btn"
                      onClick={() => {
                        setTitleDraft(chat.title);
                        setRenaming(true);
                      }}
                    >
                      Rename
                    </button>
                  )}
                </div>
              )
            ) : (
              <h2 className="chat-thread-heading">New conversation</h2>
            )}
          </div>

          <div className="chat-header-actions">
            {chat && (
              <>
                <div className="chat-owner-toggle" role="group" aria-label="Chat owner">
                  <button
                    type="button"
                    className={`chat-owner-btn ${chat.owner_scope === "me" ? "active" : ""}`}
                    aria-pressed={chat.owner_scope === "me"}
                    disabled={!canRun}
                    onClick={() => void handlePatchChat(chat.id, { owner_scope: "me" })}
                  >
                    Me
                  </button>
                  <button
                    type="button"
                    className={`chat-owner-btn ${chat.owner_scope === "org" ? "active" : ""}`}
                    aria-pressed={chat.owner_scope === "org"}
                    disabled={!canRun}
                    onClick={() => void handlePatchChat(chat.id, { owner_scope: "org" })}
                  >
                    Organization
                  </button>
                </div>

                <button type="button" className="button chat-compact-btn" onClick={() => void handleCopyShareLink()}>
                  {copiedLink ? "Link copied" : "Copy link"}
                </button>
              </>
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
        </div>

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
              <p className="chat-empty-title">Ask Cinipal anything about your services</p>
              <p className="muted">
                Type <code>/</code> for skills (<code>/metrics</code>, <code>/logs</code>, <code>/deploy</code>,{" "}
                <code>/rca</code>) or <code>@</code> to mention a service or dashboard.
              </p>
              <div className="chat-quick-starters">
                <button
                  type="button"
                  className="chat-starter-chip"
                  disabled={!canRun}
                  onClick={() => setInput("/metrics Why is @orders-sync queue backlog climbing?")}
                >
                  /metrics @orders-sync queue backlog
                </button>
                <button
                  type="button"
                  className="chat-starter-chip"
                  disabled={!canRun}
                  onClick={() => setInput("/logs Check @payment-webhook 500s in the last 30m")}
                >
                  /logs @payment-webhook 500s
                </button>
                <button
                  type="button"
                  className="chat-starter-chip"
                  disabled={!canRun}
                  onClick={() => setInput("/deploy Correlate latest rollout with stale prices")}
                >
                  /deploy correlate latest rollout
                </button>
              </div>
            </div>
          ) : (
            <ol className="chat-messages">
              {messages.map((msg) => (
                <li key={msg.id} className={`chat-message chat-message-${msg.role}`}>
                  <div className="chat-message-head">
                    <span className="chat-role">{msg.role === "user" ? "You" : "Cinipal"}</span>
                    <time dateTime={msg.created_at} className="chat-timestamp">
                      {formatTime(msg.created_at)}
                    </time>
                  </div>

                  {msg.attachment && (
                    <figure className="chat-msg-attachment">
                      <img src={msg.attachment.dataUrl} alt={msg.attachment.name} />
                      <figcaption>{msg.attachment.name}</figcaption>
                    </figure>
                  )}

                  {msg.role === "assistant" ? (
                    <ChatMarkdown text={msg.text} sparklines={msg.sparklines} citations={msg.citations} />
                  ) : (
                    <p className="chat-text">{msg.text}</p>
                  )}

                  {msg.investigationId && (
                    <Link
                      to={`/investigations/${msg.investigationId}`}
                      state={chat ? { fromChatId: chat.id } : undefined}
                      className="chat-inv-link"
                    >
                      Open investigation ({msg.investigationId}) →
                    </Link>
                  )}

                  {msg.role === "assistant" && !msg.investigationId && (
                    <div className="chat-msg-actions">
                      <button
                        type="button"
                        className="chat-msg-action-btn"
                        disabled={Boolean(taskCreatedIds[msg.id]) || Boolean(creatingTaskIds[msg.id])}
                        onClick={async () => {
                          const title = firstLineTitle(msg.text);
                          setCreatingTaskIds((prev) => ({ ...prev, [msg.id]: true }));
                          try {
                            const created = await createTask({
                              name: title,
                              description: msg.text.slice(0, 280),
                              service: "orders-sync",
                              trigger_kind: "cron",
                              trigger_expression: "0 9 * * *",
                              destination_kind: "slack",
                              destination_target: "#ops-digest",
                            });
                            addWorkspaceTask(title, chat?.id);
                            void client.invalidateQueries({ queryKey: ["tasks"] });
                            setTaskCreatedIds((prev) => {
                              const next = { ...prev, [msg.id]: created.id };
                              saveSessionRecord(CHAT_CREATED_TASKS_KEY, next);
                              return next;
                            });
                          } catch {
                            addWorkspaceTask(title, chat?.id);
                            setTaskCreatedIds((prev) => {
                              const next = { ...prev, [msg.id]: "local" };
                              saveSessionRecord(CHAT_CREATED_TASKS_KEY, next);
                              return next;
                            });
                          } finally {
                            setCreatingTaskIds((prev) => ({ ...prev, [msg.id]: false }));
                          }
                        }}
                      >
                        {taskCreatedIds[msg.id]
                          ? "Task created ✓"
                          : creatingTaskIds[msg.id]
                            ? "Creating task…"
                            : "Create task"}
                      </button>
                      {taskCreatedIds[msg.id] && (
                        <Link
                          to={taskCreatedIds[msg.id] === "local" ? "/tasks" : `/tasks/${taskCreatedIds[msg.id]}`}
                          className="chat-msg-action-link"
                        >
                          Open task →
                        </Link>
                      )}
                      <button
                        type="button"
                        className="chat-msg-action-btn"
                        disabled={Boolean(knowledgeSavedIds[msg.id]) || Boolean(savingKnowledgeIds[msg.id])}
                        onClick={async () => {
                          const title = firstLineTitle(msg.text);
                          const slug = title
                            .toLowerCase()
                            .replace(/[^a-z0-9]+/g, "-")
                            .replace(/^-|-$/g, "")
                            .slice(0, 40) || "chat-note";
                          setSavingKnowledgeIds((prev) => ({ ...prev, [msg.id]: true }));
                          try {
                            const created = await createKnowledgeFile({
                              title,
                              path: `incidents/${slug}.md`,
                              kind: "incident",
                              content: `# ${title}\n\n${msg.text}\n`,
                              linked_alert_rules: [],
                            });
                            addSavedKnowledgeNote(title, msg.text, chat?.id);
                            void client.invalidateQueries({ queryKey: ["knowledge", "files"] });
                            setKnowledgeSavedIds((prev) => {
                              const next = { ...prev, [msg.id]: created.id };
                              saveSessionRecord(CHAT_SAVED_KNOWLEDGE_KEY, next);
                              return next;
                            });
                          } catch {
                            addSavedKnowledgeNote(title, msg.text, chat?.id);
                            setKnowledgeSavedIds((prev) => {
                              const next = { ...prev, [msg.id]: "local" };
                              saveSessionRecord(CHAT_SAVED_KNOWLEDGE_KEY, next);
                              return next;
                            });
                          } finally {
                            setSavingKnowledgeIds((prev) => ({ ...prev, [msg.id]: false }));
                          }
                        }}
                      >
                        {knowledgeSavedIds[msg.id]
                          ? "Saved to knowledge ✓"
                          : savingKnowledgeIds[msg.id]
                            ? "Saving…"
                            : "Save to knowledge"}
                      </button>
                      {knowledgeSavedIds[msg.id] && (
                        <Link to="/knowledge" className="chat-msg-action-link">
                          Open in Knowledge →
                        </Link>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ol>
          )}

          {Boolean(error) && <ErrorNotice error={error} />}

          <div className="chat-composer-wrap">
            {menuKind === "slash" && (
              <div className="chat-autocomplete" role="listbox" aria-label="Skills menu">
                <p className="chat-autocomplete-head">Skills</p>
                {filteredSkills.map((skill, idx) => (
                  <button
                    key={skill.command}
                    type="button"
                    role="option"
                    aria-selected={idx === activeIndex}
                    className={`chat-autocomplete-item ${idx === activeIndex ? "is-active" : ""}`}
                    onMouseDown={(event) => {
                      event.preventDefault();
                      applySlashSkill(skill.command);
                    }}
                  >
                    <code>{skill.command}</code>
                    <span className="muted">{skill.description}</span>
                  </button>
                ))}
              </div>
            )}

            {menuKind === "mention" && (
              <div className="chat-autocomplete" role="listbox" aria-label="Mentions menu">
                <p className="chat-autocomplete-head">Services &amp; dashboards</p>
                {filteredMentions.map((item, idx) => (
                  <button
                    key={item.handle}
                    type="button"
                    role="option"
                    aria-selected={idx === activeIndex}
                    className={`chat-autocomplete-item ${idx === activeIndex ? "is-active" : ""}`}
                    onMouseDown={(event) => {
                      event.preventDefault();
                      applyMention(item.handle);
                    }}
                  >
                    <span className="chat-mention-handle">{item.handle}</span>
                    <span className="chat-mention-kind">{item.kind}</span>
                    <span className="muted">{item.label}</span>
                  </button>
                ))}
              </div>
            )}

            {attachment && (
              <div className="chat-attachment-preview">
                <img src={attachment.dataUrl} alt={attachment.name} className="chat-attachment-thumb" />
                <span className="chat-attachment-name">{attachment.name}</span>
                <button
                  type="button"
                  className="chat-attachment-remove"
                  aria-label="Remove image attachment"
                  onClick={() => setAttachment(null)}
                >
                  Remove
                </button>
              </div>
            )}

            <form className="chat-input-form" onSubmit={handleSubmit} noValidate>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                className="sr-only"
                aria-label="Upload image attachment"
                onChange={(event) => void handleFileChange(event)}
              />
              <button
                type="button"
                className="button chat-attach-btn"
                disabled={!canRun || busy}
                title="Attach image"
                onClick={() => fileInputRef.current?.click()}
              >
                Attach image
              </button>

              <label htmlFor="chat-message-input" className="sr-only">
                Chat message
              </label>
              <input
                ref={inputRef}
                id="chat-message-input"
                type="text"
                className="chat-input"
                value={input}
                placeholder="Write a message, type / for skills, or @ to mention a service…"
                disabled={!canRun || busy}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={handleInputKeyDown}
                onPaste={(event) => void handlePaste(event)}
              />
              <button
                type="submit"
                className="button primary"
                disabled={!canRun || busy || (!input.trim() && !attachment)}
              >
                Send
              </button>
            </form>
          </div>
        </section>
      </div>
    </div>
  );
}

export const page: PageModule = {
  title: "Chat",
  path: "chat",
  navOrder: 1,
  element: <Outlet />,
  children: [
    { index: true, element: <ChatPage /> },
    { path: ":id", element: <ChatPage /> },
  ],
};
