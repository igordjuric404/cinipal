import type { Chat } from "../../api/chats";
import { db, nextId } from "../db";
import { all, find, invalid, notFound, route } from "../http";
import { startMockInvestigation } from "./investigations";

const RUN = { permission: "investigations.run" } as const;
const STORAGE_KEY = "cinipal.mock.chatThreads.v1";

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

export interface RichChatMeta {
  title: string;
  pinned: boolean;
  starred: boolean;
  owner_scope: "me" | "org";
  updated_at: string;
  messages: RichChatMessage[];
}

export interface RichChatDetail extends Chat, RichChatMeta {}

type DbChat = (typeof db.chats)[number];

const metaByDb = new WeakMap<DbChat[], Map<string, RichChatMeta>>();
const hydratedDbs = new WeakSet<DbChat[]>();
let messageCounter = 1;

function isTestMode(): boolean {
  return import.meta.env.MODE === "test";
}

function getMetaMap(): Map<string, RichChatMeta> {
  let map = metaByDb.get(db.chats);
  if (!map) {
    map = new Map<string, RichChatMeta>();
    metaByDb.set(db.chats, map);
  }
  if (!hydratedDbs.has(db.chats)) {
    hydratedDbs.add(db.chats);
    if (!isTestMode()) {
      hydrateFromStorage(map);
    }
  }
  return map;
}

interface PersistedBundle {
  chats: DbChat[];
  meta: Record<string, RichChatMeta>;
}

function saveToStorage(map: Map<string, RichChatMeta>): void {
  if (typeof window === "undefined") return;
  try {
    const metaObj: Record<string, RichChatMeta> = {};
    for (const [id, value] of map.entries()) {
      metaObj[id] = value;
    }
    const bundle: PersistedBundle = { chats: db.chats, meta: metaObj };
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(bundle));
  } catch {
    // Ignore storage errors in restricted environments.
  }
}

function seedDemoThreads(map: Map<string, RichChatMeta>): void {
  if (db.chats.length > 0) return;
  const now = Date.now();
  const ago = (minutes: number) => new Date(now - minutes * 60_000).toISOString();

  const demo1Id = "chat-seed-1";
  const demo2Id = "chat-seed-2";

  db.chats.push(
    {
      id: demo1Id,
      owner: "00000000-0000-4000-8000-000000000101",
      created_at: ago(42),
      escalated_investigation_id: "inv-1007",
    },
    {
      id: demo2Id,
      owner: "00000000-0000-4000-8000-000000000101",
      created_at: ago(180),
      escalated_investigation_id: null,
    },
  );

  map.set(demo1Id, {
    title: "orders-sync queue backlog spike",
    pinned: true,
    starred: true,
    owner_scope: "org",
    updated_at: ago(14),
    messages: [
      {
        id: "seed-m-1",
        role: "user",
        text: "/metrics Why is @orders-sync queue backlog climbing?",
        created_at: ago(42),
      },
      {
        id: "seed-m-2",
        role: "assistant",
        text:
          "### Orders-sync queue & consumer snapshot\n\n" +
          "Queue depth rose from **120** to **4,860 messages** over the last 15 minutes while order intake stayed flat at `42/min` [2]. " +
          "Consumer heartbeats stopped appearing in Loki 11 minutes ago [1].\n\n" +
          "| Signal | Current | Baseline | Status |\n" +
          "| --- | --- | --- | --- |\n" +
          "| `orders_queue_depth` | 4,860 msgs | 120 msgs | Critical |\n" +
          "| `orders_consumer_rate` | 0 msg/s | 42 msg/s | Stalled |\n" +
          "| `db_pool_wait_ms` (p95) | 18 ms | 15 ms | Normal |\n\n" +
          "```mermaid\n" +
          "graph LR\n" +
          "  intake[Order Intake 42/min] -->|enqueue| queue[Orders Queue 4860]\n" +
          "  queue -->|stalled| consumer[orders-sync Consumer]\n" +
          "  consumer -->|writes| db[Postgres Orders DB]\n" +
          "```\n\n" +
          "Run `/rca` or click **Deep Investigation** to isolate the stalled consumer pod.",
        created_at: ago(41),
        sparklines: [
          {
            label: "orders_queue_depth",
            unit: "msgs",
            current: "4,860",
            baseline: "120",
            status: "critical",
            points: [110, 125, 130, 180, 420, 980, 1640, 2490, 3520, 4860],
          },
          {
            label: "orders_consumer_rate",
            unit: "msg/s",
            current: "0.0",
            baseline: "42.0",
            status: "critical",
            points: [41, 43, 42, 40, 38, 12, 0, 0, 0, 0],
          },
        ],
        citations: [
          { id: "cit-1", label: "1", title: "Cache rebuild failure in the service log" },
          { id: "cit-2", label: "2", title: "Price age by supplier" },
        ],
      },
    ],
  });

  map.set(demo2Id, {
    title: "payment-webhook 500s after key rotation",
    pinned: false,
    starred: true,
    owner_scope: "org",
    updated_at: ago(165),
    messages: [
      {
        id: "seed-m-3",
        role: "user",
        text: "/logs Check @payment-webhook signature errors over the last hour",
        created_at: ago(180),
      },
      {
        id: "seed-m-4",
        role: "assistant",
        text:
          "### Payment webhook log breakdown\n\n" +
          "Found **38 signature verification failures** clustered in a 75-second window right after the secret rotation job ran [1].\n\n" +
          "| Status | Error reason | Count | Window |\n" +
          "| --- | --- | --- | --- |\n" +
          "| `401` | `invalid_hmac_signature` | 34 | 14:12–14:13 UTC |\n" +
          "| `500` | `signing_key_reload_timeout` | 4 | 14:12 UTC |\n" +
          "| `200` | `ok` | 1,420 | Steady |\n",
        created_at: ago(179),
        sparklines: [
          {
            label: "payment_webhook_errors",
            unit: "err/m",
            current: "0.2",
            baseline: "0.0",
            status: "warn",
            points: [0, 0, 1, 14, 23, 4, 1, 0, 0, 0],
          },
        ],
        citations: [{ id: "cit-1", label: "1", title: "Cache rebuild failure in the service log" }],
      },
    ],
  });
}

function hydrateFromStorage(map: Map<string, RichChatMeta>): void {
  if (typeof window === "undefined") return;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as PersistedBundle;
      if (Array.isArray(parsed.chats) && parsed.meta) {
        const existingIds = new Set(db.chats.map((c) => c.id));
        for (const chat of parsed.chats) {
          if (!existingIds.has(chat.id)) {
            db.chats.push(chat);
            existingIds.add(chat.id);
          }
        }
        for (const [id, meta] of Object.entries(parsed.meta)) {
          map.set(id, meta);
        }
        return;
      }
    }
  } catch {
    // Fall through to seed data.
  }
  seedDemoThreads(map);
  saveToStorage(map);
}

function ensureMeta(chat: DbChat, map: Map<string, RichChatMeta>): RichChatMeta {
  let meta = map.get(chat.id);
  if (!meta) {
    meta = {
      title: "New chat",
      pinned: false,
      starred: false,
      owner_scope: "me",
      updated_at: chat.created_at,
      messages: [],
    };
    map.set(chat.id, meta);
  }
  return meta;
}

function toDetail(chat: DbChat, map: Map<string, RichChatMeta>): RichChatDetail {
  const { owner: _owner, ...base } = chat;
  const meta = ensureMeta(chat, map);
  return { ...base, ...meta };
}

function canAccess(ownerId: string, chat: DbChat, map: Map<string, RichChatMeta>): boolean {
  if (chat.owner === ownerId) return true;
  const meta = map.get(chat.id);
  return meta?.owner_scope === "org";
}

function findAccessible(ownerId: string, id: string | undefined, map: Map<string, RichChatMeta>): DbChat {
  const chat = find(db.chats, id, "chat");
  if (!canAccess(ownerId, chat, map)) throw notFound("chat");
  return chat;
}

function autoTitleFromPrompt(text: string): string {
  const cleaned = text
    .replace(/^\/[a-z0-9_-]+\s*/i, "")
    .replace(/@([a-z0-9_/-]+)/gi, "$1")
    .replace(/\s+/g, " ")
    .trim();
  if (!cleaned) return "Untitled chat";
  return cleaned.length > 52 ? `${cleaned.slice(0, 51).trimEnd()}…` : cleaned;
}

function buildContextAwareReply(
  prompt: string,
  depth: "default" | "lightning" = "default",
  attachment?: ChatAttachment,
): Pick<RichChatMessage, "text" | "sparklines" | "citations"> {
  const lower = prompt.toLowerCase();
  const modeTag = depth === "lightning" ? " *(Lightning triage)*" : "";
  const attachmentIntro = attachment
    ? `Reviewed attached image **${attachment.name}** and cross-referenced the visible spike against live telemetry.\n\n`
    : "";

  if (lower.includes("diagram") || lower.includes("architecture") || lower.includes("html") || lower.includes("report")) {
    return {
      text:
        `${attachmentIntro}### Service topology & inline status report${modeTag}\n\n` +
        "Here is the live request flow across `orders-sync` and its downstream dependencies [2]:\n\n" +
        "```mermaid\n" +
        "graph LR\n" +
        "  gateway[Checkout API] -->|HTTP| webhook[payment-webhook]\n" +
        "  webhook -->|event| sync[orders-sync]\n" +
        "  sync -->|query| cache[Price Cache]\n" +
        "```\n\n" +
        "```html\n" +
        "<div><h4>Production Health Snapshot</h4><p><strong>Orders Sync:</strong> 1 active lag alert &middot; <strong>Payment Webhook:</strong> 99.94% 2xx rate</p><ul><li>Cache warmup last succeeded 28m ago</li><li>DB pool p95 wait: 18 ms (within 50 ms budget)</li></ul></div>\n" +
        "```\n\n" +
        "Click any diagram node to inspect its connected edges, or toggle **Source** to copy the raw markup.",
      citations: [
        { id: "cit-1", label: "1", title: "Cache rebuild failure in the service log" },
        { id: "cit-2", label: "2", title: "Price age by supplier" },
      ],
    };
  }

  if (lower.includes("/deploy") || lower.includes("deploy") || lower.includes("release") || lower.includes("price")) {
    return {
      text:
        `${attachmentIntro}### Deployment & cache correlation${modeTag}\n\n` +
        "The latest production rollout of `orders-sync` (`v2.18.4`, 28m ago) coincided with `price_age_seconds` climbing past the 15-minute SLO for supplier **northwind** [2]. " +
        "Loki shows the post-deploy cache warmup job exited early [1].\n\n" +
        "| Supplier | Price age | Cache status | Last deploy |\n" +
        "| --- | --- | --- | --- |\n" +
        "| `northwind` | 47 min | Stale (warmup failed) | `v2.18.4` |\n" +
        "| `contoso` | 4 min | Healthy | `v2.18.4` |\n" +
        "| `fabrikam` | 6 min | Healthy | `v2.18.4` |\n\n" +
        "Next step: run `/rca` to open a Deep Investigation or trigger a price cache rebuild.",
      sparklines: [
        {
          label: "price_age_seconds (northwind)",
          unit: "min",
          current: "47m",
          baseline: "5m",
          status: "critical",
          points: [4, 5, 6, 8, 15, 22, 29, 36, 41, 47],
        },
      ],
      citations: [
        { id: "cit-1", label: "1", title: "Cache rebuild failure in the service log" },
        { id: "cit-2", label: "2", title: "Price age by supplier" },
      ],
    };
  }

  if (lower.includes("payment") || lower.includes("webhook") || lower.includes("500") || lower.includes("/logs")) {
    return {
      text:
        `${attachmentIntro}### Log & error signature analysis${modeTag}\n\n` +
        "Queried Loki across `@payment-webhook` and `@orders-sync` for the last 30 minutes [1]. " +
        "Errors are concentrated in webhook HMAC validation right after key rotation, with zero database connection drops.\n\n" +
        "| Service | Status | Error signature | Events (30m) |\n" +
        "| --- | --- | --- | --- |\n" +
        "| `payment-webhook` | `500` | `signing_key_reload_timeout` | 19 |\n" +
        "| `payment-webhook` | `401` | `invalid_hmac_signature` | 34 |\n" +
        "| `orders-sync` | `503` | `upstream_rate_limited` | 6 |\n\n" +
        "Type `/rca` to escalate this into a full root-cause investigation with fix verification.",
      sparklines: [
        {
          label: "payment_webhook_5xx_rate",
          unit: "%",
          current: "3.8%",
          baseline: "0.1%",
          status: "warn",
          points: [0.1, 0.1, 0.2, 0.8, 2.1, 4.4, 5.2, 4.6, 4.1, 3.8],
        },
      ],
      citations: [{ id: "cit-1", label: "1", title: "Cache rebuild failure in the service log" }],
    };
  }

  if (lower.includes("/runbook") || lower.includes("runbook")) {
    return {
      text:
        `${attachmentIntro}### Matched runbook procedure${modeTag}\n\n` +
        "Matched `runbooks/stale-prices.md` and `runbooks/webhook-signing-key.md` from Knowledge [1].\n\n" +
        "| Step | Action | Verification signal |\n" +
        "| --- | --- | --- |\n" +
        "| 1 | Confirm consumer heartbeat in Loki | Log line within 60s |\n" +
        "| 2 | Trigger `rebuild_price_cache` or `restart_consumer` | Queue depth trends down |\n" +
        "| 3 | Verify SLO recovery | `price_age_seconds < 900` [2] |\n",
      citations: [
        { id: "cit-1", label: "1", title: "Cache rebuild failure in the service log" },
        { id: "cit-2", label: "2", title: "Price age by supplier" },
      ],
    };
  }

  return {
    text:
      `${attachmentIntro}### Live telemetry triage${modeTag}\n\n` +
      "Correlated Prometheus metrics and Loki logs across `@orders-sync` and `@payment-webhook` [1][2]. " +
      "Queue depth is elevated while request rate remains steady, pointing to downstream consumer saturation rather than a traffic surge.\n\n" +
      "| Metric | Current | 24h Baseline | Delta |\n" +
      "| --- | --- | --- | --- |\n" +
      "| `orders_queue_depth` | 3,410 msgs | 120 msgs | +28x |\n" +
      "| `orders_sync_p95_ms` | 840 ms | 190 ms | +4.4x |\n" +
      "| `orders_received_rate` | 42 /min | 41 /min | +2% |\n\n" +
      "Click **Deep Investigation** or type `/rca` to escalate this thread into a full investigation.",
    sparklines: [
      {
        label: "orders_sync_p95_latency",
        unit: "ms",
        current: "840ms",
        baseline: "190ms",
        status: "warn",
        points: [185, 190, 195, 220, 310, 480, 620, 740, 810, 840],
      },
      {
        label: "orders_queue_depth",
        unit: "msgs",
        current: "3,410",
        baseline: "120",
        status: "critical",
        points: [115, 120, 140, 290, 640, 1180, 1890, 2450, 2980, 3410],
      },
    ],
    citations: [
      { id: "cit-1", label: "1", title: "Cache rebuild failure in the service log" },
      { id: "cit-2", label: "2", title: "Price age by supplier" },
    ],
  };
}

export const handlers = [
  route("get", "/api/v1/chats", {}, ({ me }) => {
    const map = getMetaMap();
    const visible = db.chats
      .filter((chat) => canAccess(me.id, chat, map))
      .map((chat) => toDetail(chat, map))
      .sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at));
    return all(visible);
  }),

  route("post", "/api/v1/chats", { ...RUN, status: 201 }, async ({ me, body }) => {
    const map = getMetaMap();
    let input: { title?: string; owner_scope?: "me" | "org" } = {};
    try {
      input = (await body<{ title?: string; owner_scope?: "me" | "org" }>()) ?? {};
    } catch {
      input = {};
    }
    const now = new Date().toISOString();
    const chat: DbChat = {
      id: nextId("chat"),
      owner: me.id,
      created_at: now,
      escalated_investigation_id: null,
    };
    db.chats.unshift(chat);
    map.set(chat.id, {
      title: input.title?.trim() || "New chat",
      pinned: false,
      starred: false,
      owner_scope: input.owner_scope === "org" ? "org" : "me",
      updated_at: now,
      messages: [],
    });
    saveToStorage(map);
    return toDetail(chat, map);
  }),

  route("get", "/api/v1/chats/:id", {}, ({ me, params }) => {
    const map = getMetaMap();
    const chat = findAccessible(me.id, params.id, map);
    return toDetail(chat, map);
  }),

  route("put", "/api/v1/chats/:id", RUN, async ({ me, params, body }) => {
    const map = getMetaMap();
    const chat = findAccessible(me.id, params.id, map);
    const meta = ensureMeta(chat, map);
    const patch = await body<Partial<Pick<RichChatMeta, "title" | "pinned" | "starred" | "owner_scope">>>();
    if (typeof patch.title === "string") {
      const cleaned = patch.title.trim();
      if (!cleaned) throw invalid("Chat title cannot be empty.");
      meta.title = cleaned;
    }
    if (typeof patch.pinned === "boolean") meta.pinned = patch.pinned;
    if (typeof patch.starred === "boolean") meta.starred = patch.starred;
    if (patch.owner_scope === "me" || patch.owner_scope === "org") meta.owner_scope = patch.owner_scope;
    meta.updated_at = new Date().toISOString();
    saveToStorage(map);
    return toDetail(chat, map);
  }),

  route("post", "/api/v1/chats/:id/messages", { ...RUN, status: 201 }, async ({ me, params, body }) => {
    const map = getMetaMap();
    const chat = findAccessible(me.id, params.id, map);
    const meta = ensureMeta(chat, map);
    const payload = await body<{
      text: string;
      depth?: "default" | "lightning";
      attachment?: ChatAttachment;
    }>();
    const trimmed = payload.text?.trim() ?? "";
    if (!trimmed && !payload.attachment) {
      throw invalid("Write a message or attach an image.");
    }
    const now = new Date().toISOString();
    const userMessage: RichChatMessage = {
      id: `msg-${Date.now()}-${messageCounter++}`,
      role: "user",
      text: trimmed || `Attached image: ${payload.attachment?.name ?? "screenshot"}`,
      created_at: now,
      depth: payload.depth,
      attachment: payload.attachment,
    };
    const reply = buildContextAwareReply(userMessage.text, payload.depth, payload.attachment);
    const assistantMessage: RichChatMessage = {
      id: `msg-${Date.now()}-${messageCounter++}`,
      role: "assistant",
      text: reply.text,
      created_at: new Date(Date.now() + 100).toISOString(),
      sparklines: reply.sparklines,
      citations: reply.citations,
    };
    meta.messages = [...meta.messages, userMessage, assistantMessage];
    if (meta.title === "New chat") {
      meta.title = autoTitleFromPrompt(userMessage.text);
    }
    meta.updated_at = assistantMessage.created_at;
    saveToStorage(map);
    return {
      chat: toDetail(chat, map),
      userMessage,
      assistantMessage,
    };
  }),

  route("post", "/api/v1/chats/:id/escalate", RUN, async ({ me, params, body }) => {
    const map = getMetaMap();
    const chat = findAccessible(me.id, params.id, map);
    if (chat.escalated_investigation_id) {
      return find(db.investigations, chat.escalated_investigation_id, "investigation");
    }
    const { context } = await body<{ context: string }>();
    const started = startMockInvestigation(me, context.trim() || "Deep investigation from a chat", "manual");
    chat.escalated_investigation_id = started.id;
    const meta = ensureMeta(chat, map);
    if (meta.title === "New chat" && context.trim()) {
      meta.title = autoTitleFromPrompt(context);
    }
    meta.messages = [
      ...meta.messages,
      {
        id: `msg-${Date.now()}-${messageCounter++}`,
        role: "assistant",
        text: `Escalated this chat to a Deep Investigation: ${started.title}`,
        created_at: new Date().toISOString(),
        investigationId: started.id,
        investigationTitle: started.title,
      },
    ];
    meta.updated_at = new Date().toISOString();
    saveToStorage(map);
    return started;
  }),
];
