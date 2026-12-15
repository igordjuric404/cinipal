# Traversal: API specification and changelog (research group T2)

Scope: the Traversal API docs (`api__*.md`), the API reference pages (`api-reference__*.md`), the OpenAPI spec file (`x-openapi.yaml-docs.traversal.com`) and the full product changelog (`changelog.md`), all in `/tmp/cinipal-research/groups/T2`. Nothing was fetched from the web. Every fact carries its source file name in brackets. Where a fact is not in the sources, the text says so.

Source key:
- `[api__overview.md]`, `[api__authentication.md]`, `[api__sessions.md]`, `[api__knowledge-files.md]` are the four narrative API pages.
- `[api-reference__sessions__<op>.md]` and `[api-reference__knowledge-files__<op>.md]` are the per-endpoint reference pages. Each repeats the OpenAPI fragment for that one operation.
- `[x-openapi.yaml-docs.traversal.com]` is the full OpenAPI 3.1.0 document. It is the most complete source for schemas and response codes.
- `[changelog.md]` is the product changelog (88 dated entries, April 10 to December 11, 2026).

---

## Part 1. API specification

### Area: API overview

#### Base URL and versioning

- Base URL for all endpoints: `https://api.traversal.com` [api__overview.md] [x-openapi.yaml-docs.traversal.com]
- Single-tenant SaaS and BYOC customers use the API endpoint exposed by their dedicated deployment instead of the base URL above. [api__overview.md]
- Sessions and Knowledge Files APIs are served under `/v1`. [api__overview.md] [x-openapi.yaml-docs.traversal.com]
- The event log endpoint is under `/v0` and is marked beta (see Area: Event logs). [x-openapi.yaml-docs.traversal.com]
- Product context (dates as announced in the changelog): the Sessions API, entry "Programmatic investigations (Sessions API)", is dated April 27, 2026 [changelog.md]. The Knowledge Files API is dated August 24, 2026 [changelog.md]. The SSE status stream on Sessions is dated August 10, 2026 [changelog.md]. The `thinking_mode` field is dated July 20, 2026 [changelog.md].

#### Error envelope (all endpoints)

Every error body has this shape [api__overview.md] [x-openapi.yaml-docs.traversal.com, schema `Error`]:

```json
{
  "error": {
    "code": "resource_exhausted",
    "message": "A human-readable explanation of the error.",
    "retry_after": 30
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `error` | object | yes | Wrapper. |
| `error.code` | string (enum) | yes | Stable machine-readable category. Clients should match this, not the message text. [api__overview.md] |
| `error.message` | string | yes | Human-readable explanation. |
| `error.retry_after` | integer | no | Suggested seconds to wait. Present only on some `429` and `503` responses. [api__overview.md] |

- When `retry_after` is in the body, the response also sends a standard `Retry-After` HTTP header with the same value. [api__overview.md] [x-openapi.yaml-docs.traversal.com]

**`error.code` enum** (exact values) [x-openapi.yaml-docs.traversal.com, schema `Error`]:
`conflict`, `internal`, `invalid_argument`, `not_found`, `payload_too_large`, `permission_denied`, `precondition_failed`, `resource_exhausted`, `unauthenticated`, `unavailable`, `unsupported_media_type`.

**HTTP status codes** [api__overview.md]

| Status | Meaning in the docs | When it occurs |
|---|---|---|
| `400` | Bad Request | Invalid body, path, query parameter or header value. `message` names the failed validation. |
| `401` | Unauthorized | Missing, invalid or revoked API key. |
| `403` | Forbidden | Insufficient role, ownership, permission or endpoint-specific access. |
| `404` | Not Found | Resource does not exist or is not visible to the caller's organization. |
| `405` | Method Not Allowed | Path exists but not for this method. Response has an `Allow` header. |
| `409` | Conflict | Request conflicts with current resource state. |
| `412` | Precondition Failed | A conditional validator (`If-Match`, `If-None-Match`) is stale or failed. |
| `413` | Content Too Large | Body exceeds endpoint limit. |
| `415` | Unsupported Media Type | Unsupported content format or encoding. |
| `429` | Too Many Requests | Endpoint-specific concurrency or rate limit reached. |
| `500` | Internal Server Error | Unexpected server error. |
| `503` | Service Unavailable | API infrastructure not available. |

- Individual endpoints may define extra status codes. [api__overview.md]
- Code-to-status pairings stated in the Knowledge Files page: `400` = `invalid_argument`; `404` = `not_found`; `409` = `conflict`; `412` = `precondition_failed`; `413` = `payload_too_large`; `415` = `unsupported_media_type`. [api__knowledge-files.md]
- Stated in the OpenAPI spec: `405` responses use the `invalid_argument` code. [x-openapi.yaml-docs.traversal.com, response `MethodNotAllowed`]
- Not stated in the sources: the exact code returned with `401`, `403`, `429`, `500` and `503` on each endpoint. The enum includes `unauthenticated`, `permission_denied`, `resource_exhausted`, `internal` and `unavailable`, but the pairings are not written out. The overview example shows `resource_exhausted` with `retry_after`.

#### Shared response headers (from the spec)

- `WWW-Authenticate: Bearer` on `401`. [x-openapi.yaml-docs.traversal.com]
- `Retry-After` (integer seconds) on `429` and, when available, `503`. [x-openapi.yaml-docs.traversal.com]
- `Allow` (comma-separated methods) on `405`. [x-openapi.yaml-docs.traversal.com]

---

### Area: Authentication

#### Key types

| Key type | Acts as | Managed at | Source |
|---|---|---|---|
| Personal | The owning user, with their current role. | **Settings → API keys** | [api__authentication.md] |
| Service account | An organization-owned account, with that account's current role, regardless of who created the key. | **Settings → Account management → Service accounts** (Admin only). | [api__authentication.md] |
| MCP | The owning user, with their current role. Works only with the MCP server, not the REST API. | **Settings → MCP** | [api__authentication.md] |

- The OpenAPI spec says the Sessions and Knowledge Files APIs accept personal and service-account keys. [x-openapi.yaml-docs.traversal.com, `bearerAuth`]
- Use a service account for shared clients and unattended workflows. Use a personal key for your own tools. [api__authentication.md]

#### Creating a personal key

1. Go to **Settings → API keys** in the web app.
2. Click **Create key**, give a descriptive name (examples given: `ci-pipeline`, `local-dev`), click **Create**.
3. Copy the key into a secret manager (examples: 1Password, AWS Secrets Manager, Vault). Traversal shows the key only once. If it is lost, create a new key and revoke the old one. [api__authentication.md]

#### Creating or adding a service-account key

- An organization Admin creates the account and its first key under **Settings → Account management → Service accounts**. [api__authentication.md]
- To add a key to an existing account: open the account, click **API keys** under **Where it runs**, then **Create API key**. [api__authentication.md]
- Save the token before closing the dialog. [api__authentication.md]

#### Using the key

- Send `Authorization: Bearer $TRAVERSAL_API_KEY`. [api__authentication.md] [x-openapi.yaml-docs.traversal.com]

#### Role and ownership rules

- Sessions endpoints require **Member** role. [api__authentication.md] [api__sessions.md]
- Knowledge Files endpoints require **member** role or higher. [api__knowledge-files.md]
- Read-only members and Setup-only users cannot create personal API keys or MCP keys. In some organizations only Org admins can create personal API keys. [api__authentication.md]
- `GET /v1/sessions` lists every API session in the organization for **Admin** keys and a narrower set for **Member** keys. [api__authentication.md]
- Follow-up requests require ownership of the session. [api__authentication.md] [api__sessions.md]
- Keys belonging to the same service account share session ownership. A replacement key on the same account can continue that account's investigations. A key from a different account cannot send follow-ups to those sessions, even within the same organization. [api__sessions.md] [api__authentication.md]
- All keys are restricted to their authenticated organization. [api__authentication.md] [api__knowledge-files.md]

#### Auth errors

| Condition | Response | Source |
|---|---|---|
| Missing, invalid or revoked token | `401 Unauthorized` | [api__authentication.md] |
| Service-account key for a disabled or deleted account | `401 Unauthorized` | [api__authentication.md] |
| Service-account key on an endpoint that requires a personal key | `401 Unauthorized` | [api__authentication.md] |
| Insufficient role, ownership, permission or endpoint-specific access | `403 Forbidden` | [api__authentication.md] |

- The sources do not name any endpoint that requires a personal key. The rule is stated, but no endpoint is listed as needing one.

#### Revocation and rotation

- Revoke personal keys under **Settings → API keys**. An Org Admin revokes service-account keys from the account's details. [api__authentication.md]
- Revocation is immediate. Later requests with the key return `401`. [api__authentication.md]
- Rotation: create and deploy a replacement key before revoking the old one. Keeping the replacement on the same service account preserves session ownership. [api__authentication.md]

#### Key hygiene (guidance from the doc)

- Name keys after the system that uses them. Use a separate key per environment or service. Rotate regularly and when someone with access leaves. Keep keys out of source control. [api__authentication.md]

---

### Area: Required roles summary

| Action | Endpoint | Minimum role | Source |
|---|---|---|---|
| Create session | `POST /v1/sessions` | `member` | [api__sessions.md] |
| List sessions | `GET /v1/sessions` | `member` (scope depends on role) | [api__sessions.md] |
| Get session | `GET /v1/sessions/{session_id}` | `member` | [api__sessions.md] |
| Stream status | `GET /v1/sessions/{session_id}/events` | `member` | [api__sessions.md] |
| Follow-up | `POST /v1/sessions/{session_id}/messages` | `member` | [api__sessions.md] |
| All Knowledge Files endpoints | `/v1/knowledge/files*` | `member` or higher | [api__knowledge-files.md] |
| Event logs (beta) | `GET /v0/event-logs` | `Admin` | [x-openapi.yaml-docs.traversal.com] |

- The spec states that the default requirement for all endpoints is the `member` role, unless an endpoint says otherwise. [x-openapi.yaml-docs.traversal.com]

---

### Area: Sessions API

Tag description: "Create, list, retrieve, and continue investigation sessions." [x-openapi.yaml-docs.traversal.com]

A session is the API object for an investigation. [api__sessions.md]

#### Session-level concepts

- **Investigations are asynchronous.** Creating a session or sending a follow-up returns immediately. Traversal investigates in the background. Wait on `GET /v1/sessions/{session_id}/events`, then read the result with `GET /v1/sessions/{session_id}`. [api__sessions.md]
- **Concurrency limit:** each organization is limited to **15 concurrent running sessions**. A running investigation and an in-flight follow-up both count. Exceeding the limit returns `429` with `retry_after` (default 30 s per the Sessions page). [x-openapi.yaml-docs.traversal.com] [api__sessions.md] [api-reference__sessions__create-a-session.md]
- **Timeout:** investigations have a **1-hour server-side timeout**. If not complete in that window, status becomes `failed`. [api__sessions.md]
- **V1 scope:** `GET /v1/sessions` returns only sessions created through the V1 API. Sessions created in the web app or in chat are never listed there. [api__sessions.md] [api-reference__sessions__list-sessions.md]
- **Investigation depth:** see `thinking_mode` below.

#### Endpoint 1: Create a session

- **Method and path:** `POST /v1/sessions`. operationId `createSession`. [x-openapi.yaml-docs.traversal.com]
- **Minimum role:** `member`. [api__sessions.md]
- **Request body:** `application/json`, schema `CreateSessionRequest`, required. [x-openapi.yaml-docs.traversal.com]

| Field | Type | Required | Constraints and meaning |
|---|---|---|---|
| `input` | string | yes | The incident description or question to investigate. |
| `idempotency_key` | string | yes | `maxLength` 128. Same key twice returns the original session with `200 OK`. Use a value tied to the upstream event (example: a PagerDuty incident ID). |
| `title` | string or null | no | `maxLength` 256. Auto-generated if omitted. |
| `time` | string or null | no | `date-time` (ISO-8601). When the incident occurred. |
| `thinking_mode` | enum `ThinkingMode` | no | See ThinkingMode below. |

- The spec example request: `input` "Our checkout service started returning 500 errors at 2024-03-15T14:30:00Z. Error rate jumped from 0.1% to 15%.", `title` "Elevated error rate in checkout service", `time` "2024-03-15T14:30:00Z", `idempotency_key` "pagerduty-incident-P12345". [x-openapi.yaml-docs.traversal.com]
- The Sessions page example also sets `thinking_mode` to `default`. [api__sessions.md]

- **Responses:**

| Status | Meaning | Body |
|---|---|---|
| `201` | Session created. | `Session` |
| `200` | Idempotency key matched an existing session. The existing session is returned unchanged. | `Session` |
| `400` | Invalid body, path, query or header. | `Error` |
| `401` | Auth failure. | `Error` |
| `403` | Role or permission failure. | `Error` |
| `405` | Method not allowed. | `Error` |
| `429` | Concurrency limit (15 running sessions) reached. Includes `retry_after`. | `Error` |
| `500` | Server error. | `Error` |
| `503` | Infrastructure unavailable. | `Error` |

[x-openapi.yaml-docs.traversal.com] [api-reference__sessions__create-a-session.md]

#### Endpoint 2: List sessions

- **Method and path:** `GET /v1/sessions`. operationId `listSessions`. [x-openapi.yaml-docs.traversal.com]
- **Minimum role:** `member`. Scope depends on the caller (see Role rules below). [api__sessions.md]
- **Query parameters:**

| Name | In | Type | Required | Constraints |
|---|---|---|---|---|
| `page` | query | integer | no | 1-indexed. `minimum` 1. |
| `limit` | query | integer | no | Sessions per page. `minimum` 1. No maximum is stated. |

- If both `page` and `limit` are omitted, all sessions are returned in one response. [x-openapi.yaml-docs.traversal.com]

- **Scope by caller role:**
  - Admin personal and Admin service-account keys: every V1 API session in the organization. [api__sessions.md]
  - Member personal keys: the API sessions their owner created **or has viewed**. [api__sessions.md]
  - Member service-account keys: only the API sessions that the service account created. [api__sessions.md]

- **Responses:** `200` `SessionList`; `401`, `403`, `405`, `500`. [x-openapi.yaml-docs.traversal.com]

#### Endpoint 3: Get a session

- **Method and path:** `GET /v1/sessions/{session_id}`. operationId `getSession`. [x-openapi.yaml-docs.traversal.com]
- **Path parameter:** `session_id` (string, format `uuid`, required, "The unique identifier of the session"). [x-openapi.yaml-docs.traversal.com]
- **Minimum role:** `member`. Member-role keys can retrieve any session in the authenticated organization by ID. [api__sessions.md]
- Returns the full conversation history. This is the only endpoint that populates `messages`. All other endpoints return `messages: null`. [x-openapi.yaml-docs.traversal.com] [api-reference__sessions__get-a-session.md]
- **Responses:** `200` `SessionWithMessages`; `401`, `403`, `404`, `405`, `500`. [x-openapi.yaml-docs.traversal.com]

#### Endpoint 4: Stream session status (SSE)

- **Method and path:** `GET /v1/sessions/{session_id}/events`. operationId `streamSessionEvents`. [x-openapi.yaml-docs.traversal.com]
- **Path parameter:** `session_id` (uuid). [x-openapi.yaml-docs.traversal.com]
- **Request headers used:** `Authorization: Bearer ...` and `Accept: text/event-stream`. [api__sessions.md] [api-reference__sessions__stream-session-status.md]
- **Response:** `200`, content type `text/event-stream`. Response headers: `Cache-Control: no-cache, no-transform`; `X-Accel-Buffering: no`. [x-openapi.yaml-docs.traversal.com]
- **Responses:** `200`; `401`, `403`, `404`, `405`, `500`. [x-openapi.yaml-docs.traversal.com]
- Detailed SSE behaviour is in the "SSE event types" section below.

#### Endpoint 5: Send a follow-up message

- **Method and path:** `POST /v1/sessions/{session_id}/messages`. operationId `sendFollowUpMessage`. [x-openapi.yaml-docs.traversal.com]
- **Path parameter:** `session_id` (uuid). [x-openapi.yaml-docs.traversal.com]
- **Request body:** `application/json`, schema `FollowUpMessageRequest`, required. [x-openapi.yaml-docs.traversal.com]

| Field | Type | Required | Meaning |
|---|---|---|---|
| `input` | string | yes | The follow-up question or instruction. |
| `thinking_mode` | enum `ThinkingMode` | no | Depth for this turn. |

- The spec example: "Can you check if the database connection pool was exhausted during the incident?" [x-openapi.yaml-docs.traversal.com]
- **Preconditions:** the session must be `idle`, or `cancelled` because a person stopped it. Otherwise the API returns `409` with `retry_after`. [x-openapi.yaml-docs.traversal.com] [api__sessions.md]
- Follow-ups count toward the same 15-concurrent-running limit. Over the limit returns `429` with `retry_after`. [x-openapi.yaml-docs.traversal.com]
- Traversal uses the full conversation history as context. [x-openapi.yaml-docs.traversal.com]
- Poll `GET /v1/sessions/{session_id}` until status is `idle` to read the reply. [x-openapi.yaml-docs.traversal.com]
- **Responses:**

| Status | Meaning | Body |
|---|---|---|
| `202` | Follow-up accepted; investigation running. | `FollowUpMessageResponse` |
| `400` | Invalid input. | `Error` |
| `401`, `403` | Auth or ownership failure. | `Error` |
| `404` | Session not found or not visible. | `Error` |
| `405` | Method not allowed. | `Error` |
| `409` | Session cannot take a follow-up. Includes `retry_after`. | `Error` |
| `429` | Concurrency limit reached. Includes `retry_after`. | `Error` |
| `500`, `503` | Server or infrastructure error. | `Error` |

[x-openapi.yaml-docs.traversal.com] [api-reference__sessions__send-a-follow-up-message.md]

- The `409` row on the Sessions page says a session can't take a follow-up when it is `running`, `follow_up_running` or `failed`, or when it was cancelled other than by a person stopping it. [api__sessions.md]

#### Endpoint 6 (beta, excluded from the public sidebar): List event logs

See Area: Event logs.

---

#### Schemas: Sessions

**`Session`** (required: `id`, `status`, `input`, `created_at`) [x-openapi.yaml-docs.traversal.com]

| Field | Type | Nullable | Notes |
|---|---|---|---|
| `id` | string, format `uuid` | no | Unique session identifier. |
| `status` | `SessionStatus` enum | no | See below. |
| `title` | string | yes | Human-readable title. |
| `input` | string | no | The original incident description or question. |
| `created_at` | string, `date-time` | no | UTC. |
| `updated_at` | string, `date-time` | yes | UTC. |
| `messages` | array of `Message` | yes | Only populated by `GET /v1/sessions/{session_id}`. `null` elsewhere. |

**`SessionWithMessages`** = `Session` with `messages` as a non-null array of `Message`. Returned by `GET /v1/sessions/{session_id}`. [x-openapi.yaml-docs.traversal.com]

**`SessionList`** (required: `sessions`, `count`, `total`) [x-openapi.yaml-docs.traversal.com] [api-reference__sessions__list-sessions.md]

| Field | Type | Nullable | Notes |
|---|---|---|---|
| `sessions` | array of `Session` | no | Sessions on this page. |
| `count` | integer | no | Number on this page. |
| `total` | integer | no | Total across all pages. |
| `prev` | integer | yes | Previous page. `null` on first page. |
| `next` | integer | yes | Next page. `null` on last page. |

**`FollowUpMessageResponse`** = `Session` plus (required: `user_message_id`, `assistant_message_id`) [x-openapi.yaml-docs.traversal.com]
- `user_message_id` (string): ID of the recorded user message. Example `msg-003-uuid`.
- `assistant_message_id` (string): ID of the assistant message that will hold the reply. Poll `GET /v1/sessions/{session_id}` until `idle`. Example `msg-004-uuid`.

**`Message`** (required: `id`, `role`, `markdown_content`, `created_at`) [x-openapi.yaml-docs.traversal.com]

| Field | Type | Notes |
|---|---|---|
| `id` | string | Unique message ID. Example `msg-001-uuid`. |
| `role` | enum `user`, `assistant` | Author. |
| `markdown_content` | string | Content in Markdown. |
| `created_at` | string, `date-time` | UTC. |

**`SessionStatus`** enum [x-openapi.yaml-docs.traversal.com]

| Value | Meaning |
|---|---|
| `running` | A new investigation is in progress. |
| `idle` | Investigation complete; ready for follow-ups. |
| `follow_up_running` | A follow-up is being processed. |
| `failed` | Investigation or follow-up errored or timed out. |
| `cancelled` | Investigation was cancelled. A session a person stopped still accepts follow-ups. |

**`ThinkingMode`** enum (spec default `auto`) [x-openapi.yaml-docs.traversal.com]

| Value | Meaning in spec | Status |
|---|---|---|
| `default` | Thorough root-cause analysis, scaled to the scope of the request. | Current name. |
| `lightning` | Quick first pass or simple lookup. | Current name. |
| `auto` | Deprecated name for `default`. | Deprecated. |
| `deep` | Deprecated name for `default`. | Deprecated. |
| `fast` | Deprecated name for `lightning`. | Deprecated. |

- Per the Sessions page: if `thinking_mode` is omitted, the session runs in `default`. [api__sessions.md]
- The same page has a note for organizations whose web app shows **Auto**, **Fast** and **Deep**: the API accepts only `auto`, `deep` and `fast`. Sending `default` or `lightning` returns `400`. Omitting `thinking_mode` then runs as `auto`, which is a `deep` investigation. [api__sessions.md]
- Response header `X-Traversal-Thinking-Mode` shows the request and resolution, for example `requested=deep; resolved=default; deprecated=true`. The `deprecated=true` part appears only when a deprecated name is sent. [api__sessions.md]
- Mapping summary: `auto` and `deep` run as `default`. `fast` runs as `lightning`. [api__sessions.md] [changelog.md, entry "Lightning and default modes"]

**`CreateSessionRequest`**, **`FollowUpMessageRequest`**: field tables above.

#### Session lifecycle and status transitions

Stated transitions [api__sessions.md] (Mermaid diagram in the source):

| From | Trigger | To |
|---|---|---|
| (new) | `POST /v1/sessions` | `running` |
| `running` | Investigation complete | `idle` |
| `running` | Investigation error or timeout | `failed` |
| `running` | Investigation cancelled | `cancelled` |
| `idle` | `POST /v1/sessions/{id}/messages` | `follow_up_running` |
| `follow_up_running` | Follow-up complete | `idle` |
| `follow_up_running` | Follow-up error | `failed` |
| `follow_up_running` | Follow-up cancelled | `cancelled` |
| `cancelled` | `POST /v1/sessions/{id}/messages`, only if a person stopped it | `follow_up_running` |

- Terminal statuses: `idle`, `failed`, `cancelled`. When a session reaches one, no work is in progress. [api__sessions.md]
- Follow-up allowed on: `idle`, or `cancelled` stopped by a person. Not allowed on other `cancelled` or on `failed`. [api__sessions.md]

#### SSE event types

The sources define exactly one named event and one comment. No other event names are documented.

| Element | Form | Details |
|---|---|---|
| `status` event | `event: status` followed by `data: <Session JSON>` | Sent immediately on connect and on every status change. `data` is a `Session` with `messages: null`. [api__sessions.md] [x-openapi.yaml-docs.traversal.com] |
| Keepalive | `: keepalive` (SSE comment line) | Sent every **15 seconds** while the session is `running` or `follow_up_running` and no status change has occurred. SSE clients ignore it. [api__sessions.md] |

- Example `data` payload fields: `id`, `status`, `title`, `input`, `created_at`, `updated_at`, `messages` (always `null`). [api-reference__sessions__stream-session-status.md]
- The stream closes after it sends a terminal status (`idle`, `failed`, `cancelled`). [api__sessions.md]
- Reconnect rule: if the connection closes before a terminal status, reconnect to the same endpoint. The first event reports the current status, so no event cursor or `Last-Event-ID` header is needed. [api__sessions.md] [x-openapi.yaml-docs.traversal.com]
- After the terminal event, call `GET /v1/sessions/{session_id}` to get the messages. [api__sessions.md]
- Client tip: set a read timeout above 15 s. [api__sessions.md]
- Polling fallback: poll `GET /v1/sessions/{session_id}` at a steady interval until status is no longer `running` or `follow_up_running`. A 5-second interval is the stated default. [api__sessions.md]
- Webhook events: none are documented in the sources.

#### Sessions-specific errors (summary)

| Code | Meaning | Source |
|---|---|---|
| `404` | Session does not exist or belongs to another organization. Checked before the event stream opens. | [api__sessions.md] |
| `409` | Follow-up not allowed in the current state. `retry_after` included. | [api__sessions.md] |
| `429` | 15 concurrent running sessions reached. `retry_after` included, default 30 s. | [api__sessions.md] |

#### Sessions examples in the sources

- curl create example with `thinking_mode: default` and `idempotency_key: pagerduty-incident-P12345`. [api__sessions.md]
- Python example (requests): create, open the SSE stream with `stream=True` and `timeout=(10, 30)`, break when the status is `idle`, `failed` or `cancelled`, then `GET` the session. [api__sessions.md]

---

### Area: Knowledge Files API

Tag description: "List, upload, download, and delete customer-authored agent knowledge." [x-openapi.yaml-docs.traversal.com]

The API manages customer-authored files that Traversal agents use during investigations. It covers runbooks, reference documents and agent skills. [api__knowledge-files.md]

#### Roots

| Root | Use | Source |
|---|---|---|
| `user_generated/` | Runbooks, architecture notes, service catalogs, reference material. | [api__knowledge-files.md] |
| `skills/` | Agent skills. Each skill is a directory with a `SKILL.md` and optional supporting files. | [api__knowledge-files.md] |

- The API does **not** expose Traversal-generated knowledge or agent memories. [api__knowledge-files.md] [x-openapi.yaml-docs.traversal.com]
- Paths outside these two roots are invalid (`400`). [api__knowledge-files.md]

#### Path rules

- Case-sensitive. [api__knowledge-files.md]
- `/` separators only. [api__knowledge-files.md]
- Relative, not absolute. [api__knowledge-files.md]
- No `.` or `..` segments. [api__knowledge-files.md]
- No control characters. [api__knowledge-files.md]
- Maximum **900 UTF-8 bytes** total, **255 bytes** per segment. [api__knowledge-files.md] [x-openapi.yaml-docs.traversal.com, parameter `KnowledgeFilePath`]
- In the URL, the path is the `{file_path}` segment (example `user_generated/runbooks/checkout.md`). [x-openapi.yaml-docs.traversal.com]

#### Supported formats and size

| Extensions | Accepted `Content-Type` |
|---|---|
| `.md`, `.markdown` | `text/markdown` |
| `.txt` | `text/plain` |
| `.csv` | `text/csv` |
| `.tsv` | `text/tab-separated-values`, `text/tsv` |
| `.json` | `application/json` |
| `.yaml`, `.yml` | `application/yaml`, `application/x-yaml`, `text/yaml` |
| `.pdf` | `application/pdf` |

- `application/octet-stream` is accepted. The stored type is then inferred from the extension. [api__knowledge-files.md] [x-openapi.yaml-docs.traversal.com]
- The extension and `Content-Type` must describe the same format. Mismatch gives `415`. [api__knowledge-files.md]
- Maximum request body: **10 MiB (10,485,760 bytes)**. Over the limit gives `413`. [api__knowledge-files.md] [x-openapi.yaml-docs.traversal.com]
- Unsupported non-identity `Content-Encoding` (for example `gzip`) gives `415`. [api__knowledge-files.md]
- The changelog notes Traversal began reading PDFs in the Knowledge Bank on October 9, 2026 (see Part 2, entry [29]). [changelog.md]

#### Endpoint 1: List knowledge files

- `GET /v1/knowledge/files`. operationId `listKnowledgeFiles`. [x-openapi.yaml-docs.traversal.com]
- Lists files under `user_generated/` and `skills/`, ordered by path. [x-openapi.yaml-docs.traversal.com] [api__knowledge-files.md]

| Query | Type | Default | Constraints |
|---|---|---|---|
| `prefix` | string | none | Must be `user_generated`, `skills`, or a path under one of those roots. Example `skills/checkout-triage`. |
| `page` | integer | 1 | `minimum` 1. |
| `limit` | integer | 50 | `minimum` 1, `maximum` 100. |

- Responses: `200` `KnowledgeFileList`; `400`, `401`, `403`, `405`, `500`, `503`. [x-openapi.yaml-docs.traversal.com]

#### Endpoint 2: Get knowledge file metadata

- `GET /v1/knowledge/files/{file_path}`. operationId `getKnowledgeFile`. [x-openapi.yaml-docs.traversal.com]
- Returns `KnowledgeFile` for one file. [x-openapi.yaml-docs.traversal.com]
- Responses: `200`; `400`, `401`, `403`, `404`, `405`, `500`, `503`. [x-openapi.yaml-docs.traversal.com]

#### Endpoint 3: Create or replace a knowledge file

- `PUT /v1/knowledge/files/{file_path}`. operationId `upsertKnowledgeFile`. [x-openapi.yaml-docs.traversal.com]
- Body is the raw file bytes. Do not wrap in JSON or multipart. [x-openapi.yaml-docs.traversal.com] [api__knowledge-files.md]
- Without a conditional header, `PUT` creates a missing file or fully replaces an existing one. [api__knowledge-files.md]

| Header | Required | Value | Effect |
|---|---|---|---|
| `If-None-Match` | no | `*` | Create only if the path does not exist. If it exists or is created concurrently, `412`. |
| `If-Match` | no | Strong ETag from current metadata, or `*` | Replace only if the ETag still matches. `412` if stale. `*` requires the path to exist. |
| `Content-Type` | yes | One of the formats above, or `application/octet-stream` | Must match the extension. |

- Responses:

| Status | Meaning | Body and headers |
|---|---|---|
| `201` | Created (new path). | `KnowledgeFileUpsert` body. `ETag` and `Location` headers (`Location` = URL of the metadata resource). |
| `200` | Existing file replaced. | `KnowledgeFileUpsert` body. `ETag` header. |
| `400`, `401`, `403`, `404`, `405` | Errors. | `Error` |
| `409` | Concurrent change still conflicting after one retry. | `Error` |
| `412` | Stale `If-Match`, or failed `If-None-Match`. | `Error` |
| `413` | Body over 10 MiB. | `Error` |
| `415` | Unsupported or mismatched type or encoding. | `Error` |
| `500`, `503` | Server errors. | `Error` |

[x-openapi.yaml-docs.traversal.com] [api-reference__knowledge-files__create-or-replace-a-knowledge-file.md] [api__knowledge-files.md]

- The spec lists `404` for `PUT`, with no explanation of when it occurs. [x-openapi.yaml-docs.traversal.com]
- Successful create example response: `path`, `content_type` `text/markdown`, `size_bytes` 2841, `sha256`, `etag`, `created_at`, `updated_at`, `created: true`. [api__knowledge-files.md]

#### Endpoint 4: Delete a knowledge file

- `DELETE /v1/knowledge/files/{file_path}`. operationId `deleteKnowledgeFile`. [x-openapi.yaml-docs.traversal.com]
- Success: `204 No Content`. Missing or hidden path: `404`. [x-openapi.yaml-docs.traversal.com]
- Optional header `If-Match` with the current ETag deletes only that version. Stale gives `412`. [x-openapi.yaml-docs.traversal.com]
- Unconditional delete retries one concurrent race, then returns `409` if another request still wins. [x-openapi.yaml-docs.traversal.com] [api__knowledge-files.md]
- Responses: `204`; `400`, `401`, `403`, `404`, `405`, `409`, `412`, `500`, `503`. [x-openapi.yaml-docs.traversal.com]

#### Endpoint 5: Download a knowledge file

- `GET /v1/knowledge/files/{file_path}/content`. operationId `downloadKnowledgeFile`. [x-openapi.yaml-docs.traversal.com]
- Streams the original bytes. [x-openapi.yaml-docs.traversal.com]
- Optional header `If-None-Match` with a previous ETag. A current match returns `304 Not Modified` with no body. [x-openapi.yaml-docs.traversal.com] [api__knowledge-files.md]
- `200` response headers: `Content-Disposition` (RFC 6266 attachment filename), `Content-Length`, `ETag`, `Cache-Control: private, no-cache, must-revalidate`, `X-Content-Type-Options: nosniff`. [x-openapi.yaml-docs.traversal.com] [api__knowledge-files.md]
- `304` response headers: `ETag`, `Cache-Control`. [x-openapi.yaml-docs.traversal.com]
- Responses: `200` (bytes), `304`; `400`, `401`, `403`, `404`, `405`, `409`, `500`, `503`. [x-openapi.yaml-docs.traversal.com]
- The spec lists `409` for download, with no explanation. [x-openapi.yaml-docs.traversal.com]

#### Schemas: Knowledge Files

**`KnowledgeFile`** (required: `path`, `content_type`, `size_bytes`, `sha256`, `etag`, `created_at`, `updated_at`) [x-openapi.yaml-docs.traversal.com]

| Field | Type | Notes |
|---|---|---|
| `path` | string | POSIX path under `user_generated/` or `skills/`. Example `user_generated/runbooks/checkout.md`. |
| `content_type` | string | Stored media type. Example `text/markdown`. |
| `size_bytes` | integer, minimum 0 | Bytes. |
| `sha256` | string | Hex SHA-256 of the bytes. Pattern `^[0-9a-f]{64}$`. |
| `etag` | string | Opaque version token for conditional requests. |
| `created_at` | string, `date-time` | |
| `updated_at` | string, `date-time` | |

**`KnowledgeFileUpsert`** = `KnowledgeFile` plus required `created` (boolean, `true` when the request created a new path). [x-openapi.yaml-docs.traversal.com]

**`KnowledgeFileList`** (required: `files`, `count`, `total`) [x-openapi.yaml-docs.traversal.com]
- `files` (array of `KnowledgeFile`), `count` (integer, this page), `total` (integer, all matching), `prev` (integer or null), `next` (integer or null).

#### ETag and conditional-write rules

- Create only if unused: `If-None-Match: *`. [api__knowledge-files.md]
- Replace only the version you read: GET metadata, keep `etag`, send it in `If-Match`. [api__knowledge-files.md]
- `If-Match: *` replaces only if the path already exists. [api__knowledge-files.md]
- Delete only the version you read: send `If-Match` with the ETag. [api__knowledge-files.md]
- Download caching: send the previous ETag in `If-None-Match`. Replace the local copy only on `200`. [api__knowledge-files.md]
- Example ETag values in the sources differ in length (`"d50c991679d03c2a7392b123eb748b4f"` in the spec, `"d50c991679d03cc0b4b29afec405e581c89fca80d3a7c31ab2e8ab7d34f3d78d"` in the docs). Both are examples only. [x-openapi.yaml-docs.traversal.com] [api__knowledge-files.md]

#### Agent skills (`skills/` root)

- A skill is a directory under `skills/` that contains `SKILL.md` and optional supporting files. [api__knowledge-files.md]
- `SKILL.md` starts with YAML frontmatter that has a unique `name` and a `description`, followed by instructions. [api__knowledge-files.md]
- Upload `SKILL.md` first (`If-None-Match: *`). Upload supporting files to the same directory with separate requests. [api__knowledge-files.md]
- Traversal validates `SKILL.md` on upload. Invalid frontmatter or a duplicate skill `name` gives `400` (per the knowledge-specific error table, `invalid_argument`). A name already taken gives `409` (`conflict`). [api__knowledge-files.md]
- The spec example skill: `name: checkout-triage`, `description: Investigate failures and latency in the checkout service.` The body references `references/services.md`. [api__knowledge-files.md]

#### Knowledge-specific errors (summary)

| HTTP | Error code | Condition | Source |
|---|---|---|---|
| 400 | `invalid_argument` | Invalid path, outside the two roots, or invalid `SKILL.md` frontmatter or duplicate skill name. | [api__knowledge-files.md] |
| 404 | `not_found` | Path does not exist or is hidden. | [api__knowledge-files.md] |
| 409 | `conflict` | Concurrent write or delete still conflicts after one retry; skill name already taken; stored metadata inconsistent. | [api__knowledge-files.md] |
| 412 | `precondition_failed` | Stale `If-Match`; file moved; `If-Match` sent for a missing path; `If-None-Match` create-only check failed. | [api__knowledge-files.md] |
| 413 | `payload_too_large` | Body over 10 MiB. | [api__knowledge-files.md] |
| 415 | `unsupported_media_type` | Unsupported or mismatched extension or `Content-Type`, or unsupported `Content-Encoding` such as `gzip`. | [api__knowledge-files.md] |

---

### Area: Event logs (beta, `/v0`)

- **Status:** beta. "available under `/v0/event-logs` while we collect feedback. It may change before stabilizing at `/v1`." [x-openapi.yaml-docs.traversal.com]
- **Excluded from docs:** the spec sets `x-excluded: true` on this operation. The T2 reference pages do not include it. [x-openapi.yaml-docs.traversal.com]
- **Method and path:** `GET /v0/event-logs`. operationId `listEventLogs`. [x-openapi.yaml-docs.traversal.com]
- **Role:** Admin only. [x-openapi.yaml-docs.traversal.com]
- **Rate limit:** 100 requests per minute. [x-openapi.yaml-docs.traversal.com]
- Returns audit events for the organization, newest first. [x-openapi.yaml-docs.traversal.com]

| Query | Type | Constraints |
|---|---|---|
| `type` | `EventLogType` enum | Filter by type, for example `integrations.update`. |
| `start_time` | string, `date-time` | Inclusive lower bound, ISO-8601 UTC. |
| `end_time` | string, `date-time` | Exclusive upper bound, ISO-8601 UTC. Must be greater than `start_time` if both set. |
| `page` | integer | `minimum` 1. |
| `limit` | integer | `minimum` 1, `maximum` 100. |

- Responses: `200` `EventLogList`; `400`, `401`, `403`, `429` (rate limit), `500`. [x-openapi.yaml-docs.traversal.com]

**`EventLogType` enum** (new values may be added; clients should treat unknown values gracefully) [x-openapi.yaml-docs.traversal.com]
`integrations.create`, `integrations.update`, `integrations.delete`, `api_keys.create`, `api_keys.delete`, `users.invite_sent`, `users.invite_accepted`, `users.role_granted`, `users.archive`, `auth.login`, `auth.logout`, `sessions.create`, `sessions.update`, `sessions.delete`.

**`EventLog`** (required: `id`, `time`, `type`, `user_id`, `user_email`, `data`) [x-openapi.yaml-docs.traversal.com]

| Field | Type | Notes |
|---|---|---|
| `id` | integer | Stable identifier. Example `482913`. |
| `time` | string, `date-time` | UTC. |
| `type` | `EventLogType` | |
| `user_id` | string or null | Null for system-driven events or deleted users. |
| `user_email` | string or null | May be null or a placeholder when the user no longer exists. |
| `data` | object | Shape depends on `type` (see below). |

- `data` for lifecycle events (anything except `.update`) is a snapshot of the resource at the time of the event. Example: `integrations.create` returns an integration snapshot with `id`, `name`, `type`, `created_by_user_id`, `created_by_user_email`. [x-openapi.yaml-docs.traversal.com]
- `data` for `.update` events is a diff: a map from field name to `{ "old": ..., "new": ... }`. Only changed fields appear. [x-openapi.yaml-docs.traversal.com]

**`EventLogList`** (required: `event_logs`, `count`, `total`): `event_logs` ordered newest first by `id`, `count`, `total`, `prev`, `next`. [x-openapi.yaml-docs.traversal.com]

---

### Area: Authentication-adjacent MCP surface

- The MCP server uses its own key type (Settings → MCP) and does not work with the REST API. [api__authentication.md]
- The MCP tool names and their parameters are **not** in the T2 sources. The changelog describes MCP capabilities (see Part 2). [changelog.md]

---

### Area: Contradictions and unclear points in the API sources

1. **Default `thinking_mode` when omitted.** `[api__sessions.md]` says omitting it runs the session in `default`. The same page's note says that for organizations on the Auto, Fast, Deep labels, omitting it runs as `auto` (a `deep` investigation). The spec default is `auto`. `[x-openapi.yaml-docs.traversal.com]` The sources do not say which applies to which organization. Treat the default as unclear.

2. **Acceptance of `default` and `lightning`.** The changelog says the Sessions API "now accepts `default` and `lightning`" with no condition. `[changelog.md, Lightning and default modes]` The Sessions page says organizations on the Auto, Fast, Deep labels get `400` for those two names. `[api__sessions.md]` The enum in the spec includes both. `[x-openapi.yaml-docs.traversal.com]`

3. **Service-account keys and MCP.** The changelog (October 7, 2026) says "Service-account keys support the Sessions API and Traversal MCP." `[changelog.md]` The authentication page says service accounts serve the REST Sessions and Knowledge Files APIs, and that MCP keys are a separate personal-owner key type under Settings → MCP that "works only with the MCP server, not the REST API." `[api__authentication.md]` The spec says only that Sessions and Knowledge Files accept service-account keys. `[x-openapi.yaml-docs.traversal.com]` Whether a service-account key works with MCP is unclear.

4. **Personal API keys and MCP.** The changelog (May 7, 2026) says personal API keys authenticate with "the Traversal API and the MCP server." `[changelog.md]` The authentication page lists MCP as its own key type with its own location. `[api__authentication.md]` Unclear whether one personal key serves both.

5. **Read-only member and API access.** The changelog says the Read-only member role can open investigations from links but cannot run investigations "in the web app, Slack, Microsoft Teams, the API, or MCP." `[changelog.md, Read-only member role]` The Sessions API requires the `member` role. `[api__sessions.md]` The sources do not say whether Read-only member satisfies that requirement. The changelog's wording implies it does not, but this is an inference.

6. **Event logs (`/v0`) and docs.** The changelog and sidebar are silent on event logs. The spec marks the operation `x-excluded: true` and beta. `[x-openapi.yaml-docs.traversal.com]` Whether it is generally available for customers is not stated.

7. **Thinking-mode names across time.** The July 20, 2026 changelog says `auto` is the default and `fast` is a "quick exploratory pass." `[changelog.md]` The November 11 changelog says `fast` was renamed `lightning`, and that `auto` and `deep` map to `default`. `[changelog.md]` The June 1, 2026 changelog introduced "Lightning mode" as a new path. `[changelog.md]` It is not clear whether lightning and fast were the same mode before November 11, or whether the UI and API differed.

8. **Status code 404 on `PUT` and `409` on download.** The spec lists these codes without describing the condition. `[x-openapi.yaml-docs.traversal.com]`

9. **Idempotent create status.** The spec returns `200` for a repeated `idempotency_key`. The spec does not say whether a repeated key with a different body is rejected. Not stated in the sources.

10. **Unpaginated session list.** With neither `page` nor `limit`, the spec returns all sessions. No maximum is given for `limit` on `GET /v1/sessions`. `[x-openapi.yaml-docs.traversal.com]` This contrasts with the Knowledge Files list, which has defaults of 1 and 50 and a maximum of 100. `[x-openapi.yaml-docs.traversal.com]`

11. **Not in the sources:** rate limits on endpoints other than Sessions (concurrency) and event logs (100 per minute); webhook events; SSE event types other than `status`; MCP tool list; CLI commands; the exact code for each `401`, `403`, `429`, `500` and `503` (see Area: API overview).

---

## Part 2. Changelog

### Area: Changelog overview

- The changelog covers **88 dated entries** from **April 10, 2026** to **December 11, 2026**, listed newest first. `[changelog.md]` (Counted from the `**Month D, YYYY**` date lines, each followed by one `## ` heading.)
- Each entry below is numbered `[1]` to `[88]` in the source's own order (newest first). The numbers are used by the product-area grouping in the next section.
- Each entry states its date, title and body as in the source. Image and video captions are noted only as "screenshot" or "video". Image URLs are omitted. The entry body is summarized in close detail, not dropped.
- Dates are the dates printed in the changelog. The sources do not give a release version for the web app.

### Area: Dated changelog (all 88 entries)

#### 2026-12-11

**[1] Traversal Connector stops without cutting requests** [changelog.md]
- From connector version **0.12.0**, a stopping Traversal Connector waits only for requests in flight. An idle connector stops at once. [changelog.md]
- Traversal routes new requests to another replica while the connector drains. [changelog.md]
- The Helm chart limits how many replicas a node drain can take at once. [changelog.md]
- Upgrading rolls the connector pods. [changelog.md]
- Link: `setup/connector.md#shutdown-and-evictions`. [changelog.md]

#### 2026-12-08

**[2] Fine-grained access (FGA) controls on integrations** [changelog.md]
- Restrict access to individual integration connections (instances) to specific users, groups and service accounts. [changelog.md]
- Only those granted access can use the connection in their investigations. [changelog.md]
- Access controls also apply to Workers and to investigations started through Slack or Microsoft Teams. [changelog.md]
- To let Workers and auto-triggered investigations use a restricted connection, grant access to the service accounts **Traversal Workers** and **Traversal Chat**. [changelog.md]
- Link: `setup/integration-access.md`. [changelog.md]

**[3] Groups** [changelog.md]
- Org admins create groups of users and service accounts in **Settings → Account management → Groups**. [changelog.md]
- A group gives each member a role, access to restricted connections, and a usage limit. [changelog.md]
- Links: `setup/roles-and-groups.md#groups`, `using-traversal/usage-limits.md#group-limits`. [changelog.md]

**[4] Read-only member role** [changelog.md]
- New role **Read-only member**. Lets someone open an investigation from its link without running investigations in the web app, Slack, Microsoft Teams, the API or MCP. [changelog.md]
- Link: `setup/roles-and-groups.md#roles`. [changelog.md]

#### 2026-12-02

**[5] Traversal Connector telemetry uses HTTPS on port 443** [changelog.md]
- From connector version **0.11.0**, telemetry goes over **OTLP/HTTP on port 443**, the port the connector already uses for the edge controller. [changelog.md]
- Earlier versions used OTLP/gRPC on port **4317**. [changelog.md]
- If the firewall allows only 4317 to the telemetry endpoint, allow 443 before upgrading. [changelog.md]
- The install and upgrade commands in the app set the new endpoints. [changelog.md]
- Link: `setup/connector.md#telemetry`. [changelog.md]

**[6] Investigate with ClickHouse** [changelog.md]
- Connect ClickHouse and query logs, traces, metrics and events with **read-only SQL** during investigations. [changelog.md]
- Traversal discovers databases and tables itself, writes its own queries, and cites results as evidence. [changelog.md]
- Works with ClickHouse Cloud and self-managed servers. [changelog.md]
- Authentication: username and password, or an mTLS proxy that presents a client certificate. [changelog.md]
- Every query is checked by Traversal and run by ClickHouse in `readonly` mode, so Traversal cannot change data or settings. [changelog.md]
- Link: `integrations/clickhouse.md`. [changelog.md]

#### 2026-11-19

**[7] Message Slack and Teams Workers from the web app** [changelog.md]
- For organizations with Workers enabled. [changelog.md]
- Message a Slack or Microsoft Teams Worker from its page in Traversal and receive its replies in the app, without returning to the channel. [changelog.md]
- Link: `using-traversal/workers.md`. [changelog.md]

**[8] More Traversal context in your MCP client** [changelog.md]
- Through the Traversal MCP server, an AI assistant can now: read investigation reports and their citations; browse the organization's knowledge; catch up on Workers. [changelog.md]
- Where Workers are enabled, it can also message a Worker and read its activity feed. [changelog.md]
- Users must reconnect the Traversal MCP server in their client to load the new tools. [changelog.md]
- Link: `using-traversal/mcp.md`. [changelog.md]

#### 2026-11-17

**[9] Workers in private Teams chats are visible only to their members** [changelog.md]
- In organizations Traversal hosts, a Worker in a Microsoft Teams group chat, meeting chat or private channel appears in the Workers console only to people in that chat. [changelog.md]
- When someone leaves the chat, they lose access to its Worker. [changelog.md]
- Workers in standard and shared channels stay visible to the whole organization. [changelog.md]
- Private channels need the app installed in the team from **package 1.6.0**, which adds the `ChannelMember.Read.Group` permission. [changelog.md]
- Link: `using-traversal/workers-console.md#who-can-see-a-worker`. [changelog.md]

#### 2026-11-11

**[10] Lightning and default modes** [changelog.md]
- Renamed investigation modes: **Fast** is now **lightning**; **deep** is now **default**. [changelog.md]
- Lightning is faster than default on average. It suits Workers and agent-to-agent work over MCP. [changelog.md]
- Default builds on deep mode, handles a wider range of questions, and adjusts how much it thinks to the scope of each one. [changelog.md]
- The Sessions API now accepts `default` and `lightning` for `thinking_mode`. `auto` and `deep` map to `default`; `fast` maps to `lightning`. [changelog.md]
- Link: `using-traversal/investigations.md#investigation-depth`. [changelog.md]

#### 2026-11-10

**[11] See answers as visuals** [changelog.md]
- Traversal can render visualizations alongside investigation results. [changelog.md]
- They appear in the web app and as images in Slack and Microsoft Teams. [changelog.md]
- Screenshot caption: a health board for a sample `checkout-api` service: a verdict, a table of six signals with 24-hour sparklines and OK, WATCH or ACT states, state tiles, the top three risks, and what was checked. [changelog.md]
- Link: `using-traversal/understanding-results.md#visuals`. [changelog.md]

#### 2026-10-22

**[12] Stop a running investigation** [changelog.md]
- Stop control in the composer, usable while a run is active. [changelog.md]
- The investigation keeps the stopped chain and how long it ran. [changelog.md]
- A new follow-up can be sent in the same thread. [changelog.md]

**[13] Keep investigations on the time window you asked for** [changelog.md]
- Traversal no longer moves the incident time when text is pasted into the new-investigation composer, or when the message box is left. [changelog.md]
- It still picks up context items from the message. The incident time can be set explicitly. [changelog.md]
- Follow-ups asking for relative periods ("today", "the last 24 hours") now use the time of the follow-up, not the time of the original investigation. [changelog.md]

**[14] Read Worker updates as structured summaries** [changelog.md]
- Worker messages from Microsoft Teams keep headings, paragraphs and lists in the web app. [changelog.md]
- Bulleted and numbered lines from Slack bot and alert messages render as lists. [changelog.md]

#### 2026-10-20

**[15] Export cleaner analytics data to CSV** [changelog.md]
- Session exports from Analytics download as standards-based CSV files. [changelog.md]
- Exports leave out internal turn fields, label each investigation with its user-facing origin, and distinguish Microsoft Teams sessions from Slack sessions. [changelog.md]

#### 2026-10-19

**[16] Compare chart values at a glance** [changelog.md]
- Charts use a cleaner style: lighter labels, clearer gridlines, a dotted hover guide, and redesigned hover cards that align each series' value. [changelog.md]
- Hovering no longer dims the other bars. [changelog.md]
- Named chart uses: Worker impact, investigation evidence, cost trends. [changelog.md]

**[17] Connect GitHub Enterprise Server with an app** [changelog.md]
- Org admins connect a GitHub Enterprise Server app from **Settings → Integrations**. [changelog.md]
- GitHub and GitLab connections can be marked **read** or **write**, so configured access is visible when an integration is reviewed. [changelog.md]

**[18] Usage limits** [changelog.md]
- Usage limits for investigations across the organization, members and Workers. Managed by org admins under **Settings → Usage**. [changelog.md]
- Separate limits for human-triggered, auto-triggered and Worker-triggered investigations. [changelog.md]
- A per-member limit that caps each member separately. [changelog.md]
- Daily and cycle limits for incident, alert and custom Workers. [changelog.md]
- A specific Worker can have its own limit. [changelog.md]
- Email alerts at percentage or credit thresholds. [changelog.md]
- Usage is shown against every configured limit. [changelog.md]
- Workers know their own limits: a Worker warns the channel when approaching one, explains when a limit stops a new investigation, and turns down a schedule its usage cannot support. [changelog.md]
- Limits apply to new investigations. Running work finishes. Follow-ups to existing investigations are not metered again. [changelog.md]
- Link: `using-traversal/usage-limits.md`. For access or setup, contact a Traversal representative. [changelog.md]

#### 2026-10-18

**[19] Faster, more resilient MCP connections** [changelog.md]
- Traversal opens only the MCP server that owns the tool it needs. Unused servers add no startup time. [changelog.md]
- A slow or misconfigured server cannot block the others. [changelog.md]
- Timed-out connections retry once. If a server still does not respond, Traversal pauses it only for that investigation run; other investigations keep trying. [changelog.md]
- Client-credentials tokens are created on first use and refreshed automatically after an authorization failure. [changelog.md]

#### 2026-10-16

**[20] A more capable ⌘K** [changelog.md]
- ⌘K now also finds Workers and Knowledge Bank files. [changelog.md]
- A new Worker can be deployed from the menu. [changelog.md]
- Workers show their live status in the results. [changelog.md]
- Screenshot: the ⌘K menu with quick actions, recent investigations and Workers with live status. [changelog.md]

**[21] Smoother long investigations** [changelog.md]
- Opening an investigation puts its steps and reply in their final positions, so the page does not jump as steps load. [changelog.md]
- In a long investigation, the side rail stays inside the chat and keeps the message being read centered. [changelog.md]
- Follow-ups no longer reload the session once per completed turn. Investigation steps stay visible after the new reply. [changelog.md]

**[22] Better GitHub Actions investigations and clearer fixes** [changelog.md]
- Traversal follows GitHub's authenticated redirects to read workflow logs and artifact ZIPs during an investigation, including large files on GitHub's result-storage hosts. [changelog.md]
- When Traversal opens a pull request or GitLab merge request, the description starts with a link to the source investigation. It explains what prompted the change and who requested it, when known. [changelog.md]

#### 2026-10-15

**[23] New Worker commands in Slack and Microsoft Teams** [changelog.md]
- **Slack:** `/traversal worker start` opens the start form. `/traversal worker stop` stops the channel's Worker. Link: `using-traversal/slack.md#start-a-worker`. [changelog.md]
- **Microsoft Teams:** `@Traversal worker-start` opens the start form. `@Traversal worker-stop` stops the Worker. Works in channels, group chats and meeting chats. Link: `using-traversal/microsoft-teams.md#start-a-worker`. [changelog.md]
- The start form lets you pick an **Incident**, **Alerts** or **Custom** Worker, and add custom instructions. [changelog.md]
- Restarting a stopped Worker brings back its previous type and instructions. [changelog.md]
- Anyone in the Traversal organization can start a Worker. Anyone in the channel can stop one. [changelog.md]

#### 2026-10-14

**[24] Azure integrations** [changelog.md]
- **Azure Resource Manager and Azure Monitor** (one connection): resource inventory and configuration; change history; Resource and Service Health; access and identity metadata; Azure Monitor logs and metrics. [changelog.md]
- Authentication: **Microsoft Entra Workload Identity Federation**. Traversal creates no credential of its own. [changelog.md]
- The customer grants **Reader** and **Log Analytics Reader** on exactly the chosen subscriptions. [changelog.md]
- **Azure DevOps:** correlates incidents with recent code changes: repositories, pull requests, diffs and review threads. Supports Azure DevOps Services and on-premises Azure DevOps Server. [changelog.md]
- Azure DevOps needs a single read-only personal access token. [changelog.md]
- Links: `integrations/azure-resource-manager.md`, `integrations/azure-devops.md`. [changelog.md]

**[25] Use Skills in any investigation** [changelog.md]
- Attach a Skill when starting an investigation or sending a follow-up. Traversal follows that procedure for the turn. [changelog.md]
- Ways to attach: start typing the Skill's name and press **Tab**, or choose **+ → Add skills**. [changelog.md]
- The Skill stays on the message, so readers can see which procedure guided the investigation. [changelog.md]
- Screenshot: the composer's + menu showing "Add files and images" and "Add skills". [changelog.md]
- Link: `using-traversal/knowledge-bank.md#skills-shape-the-steps-traversal-takes`. [changelog.md]

#### 2026-10-13

**[26] Attach any file to an investigation** [changelog.md]
- Any file type can be attached (logs, JSON, HAR captures, Excel workbooks). Unsupported files are no longer greyed out or dropped. [changelog.md]
- Excel sheets are read as tables. HAR captures are summarized request by request, leading with failures. [changelog.md]
- HAR summaries leave out headers, cookies and request bodies. [changelog.md]
- The **25 MB per-file limit** still applies. [changelog.md]

#### 2026-10-12

**[27] Traversal in private channels, shared channels, and meetings** [changelog.md]
- Add `@Traversal` to private and shared Microsoft Teams channels to investigate or deploy a Worker there. Requires the Teams admin to update to the latest Traversal app package. [changelog.md]
- Workers can join meetings on their own. A rule matches meeting names; when a matching meeting is created, Traversal joins its chat and starts a Worker. [changelog.md]
- Automatic joins need a Microsoft 365 admin to grant **three additional Graph permissions**. [changelog.md]
- Link: `using-traversal/microsoft-teams.md`. [changelog.md]

**[28] Search Datadog Flex Logs** [changelog.md]
- Traversal searches Datadog Flex Logs alongside indexed logs. [changelog.md]
- Flex often keeps months of history and the high-volume streams that indexed retention drops, so investigations can reach evidence from before the indexed window. [changelog.md]
- If the organization uses Flex, Traversal finds it automatically with no setup. [changelog.md]

#### 2026-10-09

**[29] Add PDFs to your Knowledge Bank** [changelog.md]
- PDFs (architecture docs, runbook exports, process diagrams) can be uploaded to the Knowledge Bank. [changelog.md]
- Traversal reads them during investigations, including diagrams and screenshots inside. [changelog.md]
- Previously Traversal could store a PDF but could not read it. [changelog.md]

#### 2026-10-08

**[30] Turn any investigation into a team debugging session** [changelog.md]
- Previously an investigation belonged to the person who started it. Clicking **Collaborate with Worker** hands it to a Worker. [changelog.md]
- The Worker picks up what the investigation found. The team works the problem together in one place: asking questions, chasing leads, building on findings. [changelog.md]
- If a Worker is already on the investigation, the button takes the user to it, so everyone ends up in the same session. [changelog.md]
- Screenshot: the Collaborate with Worker button and tooltip in the top right of an investigation. [changelog.md]

#### 2026-10-07

**[31] Ask a Worker what it has found so far** [changelog.md]
- When a Worker starts an investigation it now receives findings as they are produced, not only the final report. [changelog.md]
- A user can ask for an update while the investigation is running. The Worker summarizes the latest evidence, says what it is still checking, and uses those findings in the rest of the channel conversation. [changelog.md]

**[32] Service accounts for API and MCP workflows** [changelog.md]
- Scripts, pipelines and shared MCP clients get an organization-owned identity. Investigations belong to the service account. Replacement keys on the same account continue its existing sessions. [changelog.md]
- Org admins create accounts under **Settings → Account management → Service accounts**. [changelog.md]
- Admins can issue and rotate API keys, disable access, and review session activity from the last **seven days**. [changelog.md]
- Requests use the account's current role. Accounts created in the web app start with **Member** access. [changelog.md]
- Service-account keys are stated to support "the Sessions API and Traversal MCP." [changelog.md] (Contradicts the authentication page. See Part 1, contradiction 3.)
- Service accounts are rolling out by deployment. Link: `setup/service-accounts.md`. [changelog.md]

#### 2026-10-02

**[33] Investigate real-user impact with Datadog RUM** [changelog.md]
- Traversal queries Datadog Real User Monitoring during an investigation to measure customer impact and connect frontend symptoms with backend evidence. [changelog.md]
- It can count affected sessions or users; isolate regressions by route, release, browser, device or geography; inspect representative errors, resources, actions, views and long tasks. [changelog.md]
- RUM findings link to the matching query and time range in Datadog RUM Explorer. [changelog.md]
- When Datadog provides request, trace or span IDs, Traversal can continue the investigation in APM and logs. [changelog.md]
- Traversal filters RUM evidence before sending it to the agent. It does **not** retrieve Session Replay recordings. [changelog.md]
- Rolling out to enabled organizations. Requires an existing Datadog connection with access to the relevant RUM applications. Link: `integrations/datadog.md`. [changelog.md]

**[34] Investigate Kubernetes clusters** [changelog.md]
- Traversal inspects clusters using scoped, read-only `kubectl` commands. Examines workloads, events, logs, resource usage, rollout history and cluster topology. [changelog.md]
- Connect any Kubernetes-conformant cluster through a Traversal Connector using ServiceAccount credentials. Or use the AWS EKS setup with short-lived, cross-account authentication. [changelog.md]
- Kubernetes RBAC remains the authoritative boundary for what Traversal can read. [changelog.md]
- Link: `integrations/kubernetes.md`. [changelog.md]

**[35] Investigate GitHub repositories in depth** [changelog.md]
- Combines GitHub API data with a temporary checkout of an allowed repository. Can search and analyze the wider codebase, inspect remote references, and use read-only GitHub CLI operations for pull requests, issues, workflows, releases and other repository context. [changelog.md]
- Repository checkouts run in an ephemeral agent sandbox. Access is limited to repositories allowed by the GitHub integration. Customer repository writes are rejected. [changelog.md]
- Public GitHub and GitHub Enterprise are supported, including private instances reachable through a Traversal Connector. [changelog.md]
- Link: `integrations/github.md`. [changelog.md]

#### 2026-09-25

**[36] PagerDuty integration** [changelog.md]
- Pulls incident details, on-call coverage and escalation history into an investigation: who is on call now, what is firing, and how an incident has escalated. [changelog.md]
- A single read-only API key is needed to connect. [changelog.md]
- Link: `integrations/pagerduty.md`. [changelog.md]

#### 2026-09-17

**[37] Pinned Workers in the sidebar** [changelog.md]
- Pin a Worker from the Workers page. It appears in the left sidebar with a live status beacon and a badge for its platform. [changelog.md]
- The beacon updates as the Worker's state changes. Hovering a row shows what the Worker is working on; an **Unpin** action is available. [changelog.md]
- Link: `using-traversal/workers-console.md#track-the-fleet`. [changelog.md]

**[38] Set up the Traversal Connector and Processor yourself** [changelog.md]
- Deploy and manage the Traversal Connector and Traversal Processor from the **Integrations** page. [changelog.md]
- Connector: open the **Connectors** tab, create a Traversal Connector and name it, sign its certificate in the UI. Traversal gives deploy commands and shows health and connection status once running. [changelog.md]
- Processor: open the **Processors** tab, create a Traversal Processor, sign its certificate, pick a size for the log volume, and watch ingestion status. [changelog.md]
- Links: `setup/connector.md`, `setup/processor.md`. [changelog.md]

#### 2026-09-15

**[39] The new and improved Knowledge Bank is generally available** [changelog.md]
- Knowledge Bank has four sections: the **Traversal Wiki**, **Memories**, **Uploaded docs** and **Skills**. [changelog.md]
- **Traversal Wiki:** Traversal's own documentation of the environment, organized by service and written from connected systems. Regenerated as systems change; each pass reports what was added, updated and removed. A comment on a page carries the correction forward. [changelog.md]
- **Memories:** durable facts picked up while working. Traversal proposes them and waits for a person to approve, in the web app or in the same Slack thread. [changelog.md]
- **Skills:** the team's own procedures that shape investigation steps. [changelog.md]
- **Uploaded docs:** runbooks, business constraints and workarounds. [changelog.md]
- Skills and uploaded docs are editable in place and shared organization-wide. Every member, not only admins, can browse, contribute and review. [changelog.md]
- Link: `using-traversal/knowledge-bank.md`. [changelog.md]

**[40] Investigate live AWS infrastructure** [changelog.md]
- Uses the AWS Account integration to inspect the live environment. The agent can describe resources, read configuration and pull operational data across EC2, EKS, RDS, Lambda, load balancers and networking. [changelog.md]
- Access is read-only, through a cross-account IAM role with short-lived STS credentials. No long-lived AWS keys. [changelog.md]
- Download the pre-filled CloudFormation template from Traversal and deploy it in each AWS account to investigate. [changelog.md]
- Link: `integrations/aws-cli.md`. [changelog.md]

#### 2026-09-10

**[41] Deploying a new Worker explains your options** [changelog.md]
- Each Worker-type option describes itself as it is selected. [changelog.md]
- **Incident Worker:** investigates as soon as it joins and writes the postmortem at the end. [changelog.md]
- **Alert Worker:** triages every alert and replies in its thread with a verdict, recognizing repeat alerts and reusing prior work. [changelog.md]
- **Custom Worker:** no preset behavior; follows the instructions given. [changelog.md]
- Screenshot: the Deploy Worker dialog with Incident, Alert and Custom options. [changelog.md]

#### 2026-09-08

**[42] Investigation links in Slack** [changelog.md]
- A link to an investigation from a Worker renders as a mention chip: an icon plus the investigation's title. [changelog.md]
- Investigations started by a Worker or an MCP client are now named for their subject, not the request. Example: "Grafana query failures" instead of "Investigate Grafana query failures". Existing titles unchanged. [changelog.md]
- Link: `using-traversal/slack.md`. [changelog.md]

#### 2026-09-04

**[43] Edit custom instructions from chat** [changelog.md]
- Previously custom instructions were edited on the Workers page. Now a user can state the change in chat (Slack, Microsoft Teams or a web Worker) and the Worker updates its own instructions. [changelog.md]
- Examples: prioritize or ignore certain alerts; have an Incident Worker tag the responsible team; point a Worker at the deployment dashboard first. [changelog.md]
- The direction persists days later. [changelog.md]
- Distinction stated in the entry: a **memory** is a fact about the systems, held until a person approves it and then available across the organization. A **schedule** sets when a Worker checks in. A **standing instruction** governs how one Worker handles one channel, and applies only there. [changelog.md]
- Link: `using-traversal/worker-features.md#custom-instructions`. [changelog.md]

#### 2026-09-03

**[44] Custom Workers** [changelog.md]
- Custom Workers use the same Worker capabilities for work that is neither an incident bridge nor an alert feed. [changelog.md]
- Give a Custom Worker a mission in plain language; it follows the channel and acts on that direction. [changelog.md]
- Suggested deployments: a deployment channel (watch a rollout and flag a regression-causing change); a support channel (surface the recurring problem behind customer reports); a team or project channel (keep a running picture of ongoing work). [changelog.md]
- Pick **Custom** as the use case when deploying a Worker, then write its mission. It appears as "Traversal Custom Worker" and can be filtered on the Workers page. [changelog.md]
- Link: `using-traversal/workers.md`. Incident Workers and Alert Workers are described as opinionated packages of the same intelligence. [changelog.md]

#### 2026-09-02

**[45] The Traversal Workers release** [changelog.md]
- **Incident Workers are generally available.** Nothing to invoke: a Worker joins when the channel opens and helps across the incident lifecycle. It investigates before anyone asks, adapts as evidence changes, verifies recovery against live telemetry rather than a deployed fix, and drafts the post-mortem afterward. Workers are now the default incident experience. [changelog.md]
- Feedback from thousands of incidents in public beta is described as "overwhelmingly positive." Vendor claim. [changelog.md]
- **Alert Workers are in public beta.** They triage and prioritize every alert, escalate the ones that matter, reuse earlier work on a familiar fire, and point out alert definitions worth fixing. [changelog.md]
- **Web experience** for both: a console to deploy Workers, set auto-deploy rules, and see the whole fleet; and a detailed view per Worker with a live scratchpad, activity feed, private chat, schedules and custom instructions. [changelog.md]
- Workers are native to Slack and Microsoft Teams. [changelog.md]
- Screenshot/video: Traversal proposes Alert and Incident Workers to deploy and the naming conventions to auto-deploy against, after a workspace scan. [changelog.md]
- Links: `using-traversal/incident-workers.md`, `using-traversal/alert-workers.md`, `using-traversal/workers-console.md`, launch blog post. [changelog.md]

#### 2026-08-31

**[46] Approve memories from Slack** [changelog.md]
- When Traversal proposes a memory during a Slack investigation, it can be approved or rejected in the same thread. [changelog.md]
- The card shows the memory name and the text being saved. [changelog.md]
- The memory stays pending until a person decides, the same as in the web app. [changelog.md]
- Link: `using-traversal/slack.md`. [changelog.md]

#### 2026-08-25

**[47] Amazon CloudWatch integration** [changelog.md]
- Connects directly to Amazon CloudWatch to pull metrics and logs during investigations, using a **cross-account IAM role**. [changelog.md]
- Deploy a CloudFormation template in the AWS account to read from. CloudWatch signals are correlated with other connected telemetry. [changelog.md]
- Link: `integrations/cloudwatch.md`. [changelog.md]

#### 2026-08-24

**[48] Manage Knowledge Bank content through the API** [changelog.md]
- The Knowledge Files API lets the customer list, upload, download, replace and delete runbooks, reference documents and agent skills. [changelog.md]
- Covers team-authored documentation and skills. Does **not** expose Traversal's auto-created knowledge or agent memories. [changelog.md]
- Link: `api/knowledge-files.md`. [changelog.md]

**[49] The new Knowledge Bank** [changelog.md]
- Knowledge Bank became one place for everything Traversal knows about the systems. The tabs at this date: **Skills**, **Uploaded documentation**, **Memories** and **Auto-created**. [changelog.md]
- **Auto-created:** Traversal's own documentation written from connected integrations (code, metrics, logs, traces, alerts, tickets, existing docs). Regenerated as systems change. A comment can add what the data does not show. [changelog.md]
- **Skills:** reusable procedures that shape investigation steps. [changelog.md]
- **Documentation:** runbooks, context files, and constraints and workarounds. [changelog.md]
- **Memories:** what Traversal learned; proposed, then approved by a person. [changelog.md]
- Screenshot: summary metrics, search, tabs for Skills, Uploaded documentation, Memories and Auto-created. [changelog.md]
- Naming: on September 15 the same sections are named Traversal Wiki, Memories, Uploaded docs and Skills. See Part 2 naming note below. [changelog.md]

#### 2026-08-10

**[50] Traversal comes to Microsoft Teams** [changelog.md]
- Available in Microsoft Teams. Mention **@Traversal** in a channel, group chat or direct chat with an incident description. [changelog.md]
- It runs a root-cause investigation across connected observability tools and posts the report back in the thread, with citations and a link to the full session in the web app. [changelog.md]
- Follow-up questions in the same thread dig deeper. [changelog.md]
- A Teams administrator installs the app once. Links: `integrations/microsoft-teams.md`, `using-traversal/microsoft-teams.md`. [changelog.md]

**[51] Stream session status over the API** [changelog.md]
- New Server-Sent Events endpoint `GET /v1/sessions/{session_id}/events`. Connect once to get the current status and each change, rather than polling. [changelog.md]
- Sends keepalive comments during long investigations. Closes when the session becomes `idle`, `failed` or `cancelled`. [changelog.md]
- Retrieve the final conversation with `GET /v1/sessions/{session_id}`. [changelog.md]
- Link: `api/sessions.md#stream-status-updates`. [changelog.md]

#### 2026-07-23

**[52] Throughput improvements for the Traversal Processor** [changelog.md]
- Traversal Processor **0.4.0** ships with the **0.4.0 Helm chart**, with a rebuilt ingest and processing engine. [changelog.md]
- Higher throughput: up to about **80,000 records/s (about 300 MB/s) per pod** on the `large` size tier. Vendor-stated figure. [changelog.md]
- One-knob sizing: `size: normal|large` sets CPU, memory and internal tuning to validated presets. [changelog.md]
- More detailed `processor.*` metrics. [changelog.md]
- The Helm chart changelog includes a **breaking values-file reorganization**. Link: `setup/processor-changelog.md`. [changelog.md]

#### 2026-07-20

**[53] Choose investigation depth over the Sessions API** [changelog.md]
- The Sessions API accepts optional `thinking_mode` on session creation and on follow-ups. `deep` forces thorough root-cause analysis; `fast` is a quick exploratory pass; default `auto` lets Traversal decide. [changelog.md]
- Existing integrations need no changes. [changelog.md]
- Follow-ups now count toward the same per-organization concurrency limit as new sessions. A burst of follow-ups gets a `429` the same way. [changelog.md]

**[54] A clearer picture of Traversal adoption** [changelog.md]
- The Analytics page was revamped. Available to Org Admins at `app.traversal.com/analytics`. [changelog.md]
- **Usage over time:** sessions and active users, with period-over-period comparison. [changelog.md]
- **Who is using Traversal:** top users, top channels, a Top Investigators panel, and an activity heatmap. [changelog.md]
- **Session detail:** breakdowns by origin: **Web, Slack, API, MCP**. [changelog.md]
- Screenshot: at-a-glance metrics, sessions over time, breakdowns by origin. [changelog.md]

#### 2026-07-13

**[55] Workers read live incident transcripts** [changelog.md]
- A Worker can read a live video-call transcript during an incident and fold it into its work. [changelog.md]
- It picks up what is said out loud but never typed in Slack: the fix someone tried, the theory on the call, and reactions to Traversal's suggestions. [changelog.md]
- Traversal distills the transcript to what matters rather than passing the raw feed to the Worker. [changelog.md]
- Live transcripts are in **private beta**. Customers connect through their Traversal contact. [changelog.md]

#### 2026-07-11

**[56] Jump to anything with ⌘K** [changelog.md]
- Press **⌘K** anywhere in the web app for quick search. Start a new investigation, jump to a past one by name, or open integrations. [changelog.md]
- Arrow keys move through the list; **Enter** opens. [changelog.md]
- Screenshot: New investigation, Integrations and a searchable list of past investigations. [changelog.md]

#### 2026-07-09

**[57] 24-hour time format** [changelog.md]
- New **Time format** option in personalization settings: **Standard (12-hour)** or **Military (24-hour)**. [changelog.md]
- Applies across the app: evidence displays, investigation timelines, times typed into an investigation, and every timestamp. [changelog.md]

#### 2026-07-07

**[58] Single-tenant SaaS deployment** [changelog.md]
- A deployment option between multi-tenant SaaS and full BYOC. [changelog.md]
- A dedicated single-tenant Traversal instance in an isolated, Traversal-operated AWS account. Own domain. No infrastructure shared with another customer. **SSO required**. [changelog.md]
- Data encrypted at rest (**AES-256**) and in transit (**TLS 1.3**). [changelog.md]
- Link: `architecture/intro.md`. [changelog.md]

#### 2026-07-01

**[59] Navigate long sessions** [changelog.md]
- A navigator moves through a long session by question-and-answer pairs. Jump straight back to any exchange; hover to preview. [changelog.md]
- Screenshot: navigating a long session by its Q&A pairs. [changelog.md]

#### 2026-06-30

**[60] Traversal Workers** [changelog.md]
- Status at this date: beta (the source heading has no beta label). [changelog.md]
- A Worker joins a channel and works alongside the team, reading the situation, gathering context, and acting on its own where it judges action worthwhile. [changelog.md]
- During an incident, a Worker joins when the channel is created, investigates autonomously, follows the incident in real time, and drafts a post-mortem when it resolves. [changelog.md]
- Workers were in beta at this date, **enabled per team**. Links: `using-traversal/workers.md`, launch announcement. [changelog.md]

#### 2026-06-26

**[61] Timezone preference** [changelog.md]
- A personal timezone in personalization settings. Every timestamp shows in local time instead of UTC. [changelog.md]

#### 2026-06-25

**[62] Connect your own MCP servers** [changelog.md]
- Any external MCP server can be connected as a data source. Its tools become available to the agent during investigations. [changelog.md]
- Examples: an internal service or a third-party MCP server. [changelog.md]
- Link: `integrations/mcp-servers.md`. [changelog.md]

#### 2026-06-23

**[63] New navigation rail** [changelog.md]
- Redesigned left navigation rail for moving between sessions, integrations and settings. [changelog.md]
- Screenshot: the redesigned rail. [changelog.md]

#### 2026-06-22

**[64] Run MCP investigations in the background** [changelog.md]
- Investigations over MCP can run in the background. An agent can start one and keep working, then collect the result. [changelog.md]
- Several investigations can run at once. [changelog.md]

#### 2026-06-21

**[65] Channel management** [changelog.md]
- A new settings page lists every Slack channel Traversal is active in, with management in one place. [changelog.md]
- From this page, turn on **Alert Intelligence** for a channel and set its custom instructions, so every investigation in that channel follows the same guidance. [changelog.md]
- Link: `using-traversal/customization.md`. [changelog.md]

#### 2026-06-20

**[66] Smoother follow-up quoting** [changelog.md]
- Highlight text in a response, click **Add to chat**. The text attaches to the next message, the composer is focused, and the quote is shown. [changelog.md]
- Screenshots: selecting text and clicking Add to chat; the quoted snippet attached in the composer. [changelog.md]

#### 2026-06-18

**[67] Generate files to download** [changelog.md]
- The agent can produce downloadable files such as reports, PDFs and spreadsheets. Ask for a deliverable and it is produced inline and can be downloaded from the session. [changelog.md]
- Screenshot: a downloadable Excel deliverable in a session. [changelog.md]

#### 2026-06-16

**[68] Slack session visualization** [changelog.md]
- Sessions that start in Slack render with a custom Slack visualization in the web chat. It shows who sent each message, which channel it came from, and whether custom instructions applied. [changelog.md]
- Alerts render more cleanly, so a Slack-triggered investigation reads clearly in the web app. [changelog.md]
- Screenshot: a metric alert in the web app. [changelog.md]

#### 2026-06-14

**[69] Ask Traversal how it works** [changelog.md]
- Traversal answers questions about its own documentation, so users can ask how a feature works in the workflow. [changelog.md]
- New users can have Traversal onboard them, walking through what it does and how to get the most out of it. [changelog.md]
- Screenshot: Traversal answering a new user's question. [changelog.md]

#### 2026-06-12

**[70] Custom instructions** [changelog.md]
- Standing instructions so preferences do not need re-typing, for example pointing at runbooks, prescribing steps, or output preferences such as "be brief" or "suggest an owning team". [changelog.md]
- Two layers: **Personalization** (own instructions applied to every investigation, in Slack and the web app) and **Channel custom instructions** (applied to every investigation in a Slack channel, regardless of who runs it). [changelog.md]
- Admins can toggle **Alert Intelligence** per channel from the same console. [changelog.md]
- Link: `using-traversal/customization.md`. [changelog.md]

**[71] Connect over MCP with or without a trailing slash** [changelog.md]
- The MCP endpoint works whether or not the client includes a trailing slash. [changelog.md]

#### 2026-06-11

**[72] Overhauled chain-of-thought** [changelog.md]
- The "chain-of-thought" loading state was redesigned to be clearer and to show what the agent is doing, including which integrations it is using and when. [changelog.md]
- Screenshot: reasoning steps during an investigation. [changelog.md]

#### 2026-06-09

**[73] Redesigned login page** [changelog.md]
- The login page was rebuilt on the new design system. [changelog.md]
- Screenshot: the redesigned login page. [changelog.md]

#### 2026-06-07

**[74] A new design system** [changelog.md]
- New design system across every page: lighter borders, larger corner radii, a refined color palette, improved legibility, and a polished dark mode. [changelog.md]
- Most noticeable on the home page, the session view, and in code snippet rendering. [changelog.md]

#### 2026-06-01

**[75] Lightning mode** [changelog.md]
- A fast investigation path for the rapid back-and-forth of agent-to-agent work over MCP. [changelog.md]
- A first pass typically returns in **30 seconds to two minutes**. Vendor-stated. [changelog.md]
- A follow-up can go deeper. [changelog.md]
- Naming: this entry introduces "Lightning mode"; the November 11 entry describes Fast as renamed to lightning. See Part 2 naming note. [changelog.md]

#### 2026-05-22

**[76] Tune the definitions of noisy alerts** [changelog.md]
- When Alert Intelligence flags an alert as noise, its response includes a **Tune Alert Definition** button. [changelog.md]
- Clicking it drafts an updated alert definition that stops the alert firing on non-issues. It is ready for review and apply. [changelog.md]
- Screenshot: the drafted alert-definition update. [changelog.md]

**[77] PrivateLink connectivity** [changelog.md]
- Connect the environment to Traversal over **AWS PrivateLink**. Traffic stays on the AWS backbone and does not cross the public internet. [changelog.md]
- With the outbound-only Connector, gives a fully private data path with no public endpoints. [changelog.md]
- Link: `setup/privatelink.md`. [changelog.md]

#### 2026-05-15

**[78] Traversal Connector** [changelog.md]
- A lightweight, **outbound-only** service deployed in the customer environment to reach private data sources (databases, internal APIs, on-prem observability) with no inbound access. [changelog.md]
- Opens a single encrypted outbound tunnel. No inbound firewall rules. Nothing in the network is exposed or listening for external traffic. [changelog.md]
- Runs entirely in the customer environment. [changelog.md]
- Link: `architecture/connector.md`. [changelog.md]

#### 2026-05-14

**[79] Redaction with the Processor** [changelog.md]
- The Traversal Processor runs alongside the Connector and **redacts** sensitive data (PII, secrets, customer identifiers, or any defined fields) before it leaves the network. [changelog.md]
- Rules are customer-owned: **regex patterns** and **structured JSON keys**. Only explicitly allowed data reaches Traversal; sensitive values never reach the control plane. [changelog.md]
- Link: `setup/redaction.md`. [changelog.md]

#### 2026-05-12

**[80] Request analysis** [changelog.md]
- When an investigation traces a request across services, an inline **request-analysis** component is rendered in the answer. [changelog.md]
- It shows a diagram of the request's path across services, where it broke, and the errors at each hop, with the key logs. [changelog.md]
- It can pull from many log indices at once. [changelog.md]
- Screenshot: the request-analysis diagram with error logs. [changelog.md]

#### 2026-05-07

**[81] Personal API keys** [changelog.md]
- Users create and manage their own API keys from settings. Keys authenticate with the Traversal API and the MCP server. [changelog.md]
- Link: `api/overview.md`, `using-traversal/mcp.md`. [changelog.md]
- See contradiction 4 in Part 1 on MCP keys. [changelog.md]

#### 2026-05-05

**[82] Alert summary reports** [changelog.md]
- In any alert channel, `/traversal alert-summary` generates an insights report over a chosen period. [changelog.md]
- A digest of what fired, how often, and what is worth attention. Helps spot noisy monitors and recurring issues. [changelog.md]
- Screenshots: a report classifying fires into **Address Now**, **Address Soon** and **Improve the Alert**; a detailed breakdown with per-alert findings and trends. [changelog.md]

#### 2026-04-28

**[83] Alert Intelligence** [changelog.md]
- Traversal replies to **every** alert in the Slack channels it watches with an assessment: how urgent it is and why, and, for noisy alerts, how to tune them. No tagging needed. [changelog.md]
- Assessment includes a verdict, what is happening, impact, and suggested fixes. [changelog.md]
- Caching: if a new alert shares a root cause with one already investigated, Traversal reuses that finding rather than re-deriving it. [changelog.md]
- Link: `using-traversal/alert-workers.md`. [changelog.md]

#### 2026-04-27

**[84] Programmatic investigations (Sessions API)** [changelog.md]
- Start investigations, ask follow-ups and pull results entirely over HTTP with a self-service API key. [changelog.md]
- Same capabilities as the app, for scripts, runbooks and internal tools. [changelog.md]
- Link: `api/overview.md`. [changelog.md]

#### 2026-04-24

**[85] Easier integration setup** [changelog.md]
- Every integration shows a live **connection-health badge**. [changelog.md]
- Credentials are verified when connected, and rolled back if they fail. [changelog.md]
- A test query can be run against a connected integration from settings. [changelog.md]
- Screenshots: the integrations page and the add-integration dialog. [changelog.md]

#### 2026-04-15

**[86] Work with Traversal from your AI client (MCP)** [changelog.md]
- The Traversal MCP server lets any compatible AI client (examples: Claude Code, Cursor, Claude Desktop) run investigations, ask follow-ups and retrieve results. [changelog.md]
- When called from another agent, Traversal acts as a peer that the local agent works alongside, handing work back and forth until the incident is understood. [changelog.md]
- Link: `using-traversal/mcp.md`. [changelog.md]

#### 2026-04-13

**[87] Post-mortems** [changelog.md]
- Traversal produces a first-draft post-mortem: the timeline, what happened, and follow-ups, so the team can focus on fixes. [changelog.md]
- Generated on demand by tagging Traversal. [changelog.md]
- Link: `using-traversal/post-mortems.md`. [changelog.md]

#### 2026-04-10

**[88] Knowledge Bank** [changelog.md]
- The first Knowledge Bank entry. Teaches Traversal the operational context that lives in the team's heads: which services are business-critical, which alerts are usually noise, how the team debugs an issue. [changelog.md]
- Link: `using-traversal/knowledge-bank.md`. [changelog.md]

### Area: Changelog naming and dating notes

- **Renames over time.** Knowledge Bank tabs: Aug 24 gave "Skills, Uploaded documentation, Memories, Auto-created" [changelog.md]; Sep 15 gave "Traversal Wiki, Memories, Uploaded docs, Skills" [changelog.md]. The Auto-created section appears to be the Traversal Wiki, but the changelog does not state the rename.
- **Mode names.** Lightning mode (June 1) and the Fast-to-lightning rename (November 11) are not explained together. See Part 1, contradiction 7.
- **Workers maturity.** Workers were in beta on June 30 [changelog.md]; Incident Workers were GA and Alert Workers in public beta on September 2 [changelog.md]. "Alert Intelligence" (April 28) and "Alert Workers" (September 2) are linked in the links but the relationship is not stated in the changelog. Alert Intelligence appears again in June 20, June 12 and May 22 entries as a per-channel toggle [changelog.md].
- **Dates.** The sources give no release versions for the web app. Connector and Processor versions appear in entries [1], [5], [52].

---

## Part 2 (continued). Changelog grouped by product area

Each changelog entry appears in exactly one group. Numbers refer to the dated list above. Cross-area entries are placed in the group of their main subject.

### Area group: Workers

Entries: [7] [9] [23] [30] [31] [37] [41] [43] [44] [45] [55] [60] (12 entries)

- Deployment and types: Incident, Alert, Custom [41] [44] [45] [23]. Auto-deploy and naming conventions proposed after a workspace scan [45].
- Web surface: console, per-Worker detail with live scratchpad, activity feed, private chat, schedules, custom instructions [45]; pinned Workers in sidebar [37]; ⌘K finds Workers [20].
- Access: visibility of Workers in private Teams chats [9]; anyone in the organization can start a Worker and anyone in the channel can stop one [23].
- Interaction: message a Worker from the web app [7]; ask a Worker for findings so far [31]; collaborate with a Worker on an investigation [30]; edit instructions in chat [43]; read live call transcripts (private beta) [55].
- Lifecycle: beta on June 30 [60]; Incident GA and Alert public beta on September 2 [45].

### Area group: Investigations

Entries: [10] [11] [12] [13] [25] [26] [59] [66] [67] [69] [72] [75] [80] [87] (14 entries)

- Modes: lightning and default [10]; lightning on June 1 [75]; thinking depth is also an API field [53].
- Control: stop a run [12]; keep the time window [13].
- Output: visuals [11]; request analysis [80]; chain-of-thought redesign [72]; generated downloadable files [67]; post-mortems [87].
- Inputs: attach any file [26]; Skills [25]; quote text into follow-up [66].
- Navigation and help: navigate long sessions [59]; ask how Traversal works [69].

### Area group: Chat surfaces (Slack and Microsoft Teams)

Entries: [14] [27] [42] [50] [68] (5 entries)

- Teams launch with @Traversal [50]; private and shared channels and meetings [27].
- Message formatting: structured summaries in Teams and Slack [14]; Slack links as mention chips [42]; Slack session visualization in the web chat [68].
- Note: slash and mention commands for Workers are in entry [23]. Channel-level settings are in the Customization group.

### Area group: Integrations

Entries: [6] [17] [22] [24] [28] [33] [34] [35] [36] [40] [47] [62] [85] (13 entries)

- Observability and data: ClickHouse [6]; Datadog Flex Logs [28]; Datadog RUM [33]; CloudWatch [47]; PagerDuty [36]; Azure Resource Manager, Azure Monitor and Azure DevOps [24]; AWS live infrastructure [40].
- Code and delivery: GitHub repositories [35]; GitHub Enterprise Server app [17]; GitHub Actions logs and PR descriptions [22].
- Platform: Kubernetes [34]; custom MCP servers [62].
- Setup: easier integration setup and health badges [85].
- Access: FGA on connections [2] is listed under Access and governance.

### Area group: Alerts

Entries: [76] [82] [83] (3 entries)

- Alert Intelligence replies to every alert in watched Slack channels [83].
- Alert summary reports with `/traversal alert-summary` [82].
- Tune Alert Definition drafts a changed alert definition [76].
- Related: per-channel Alert Intelligence toggle [65] [70].

### Area group: Knowledge Bank

Entries: [29] [39] [46] [49] [88] (5 entries)

- Introduction [88]; the new Knowledge Bank with four kinds of knowledge [49]; GA with four sections [39].
- Uploads: PDFs readable [29].
- Memories: approve from Slack [46]. Memories are approved by a person in the web app and in Slack.
- API: Knowledge Files API [48].

### Area group: API, MCP and identity

Entries: [8] [19] [32] [48] [51] [53] [64] [71] [81] [84] [86] (11 entries)

- REST API: Sessions API [84]; personal API keys [81]; service accounts [32]; SSE status stream [51]; thinking depth on the API [53]; Knowledge Files API [48].
- MCP: connect with or without trailing slash [71]; background investigations [64]; faster and more resilient connections [19]; more context through MCP (reports, knowledge, Workers) [8]; MCP as a peer for local agents [86].

### Area group: Access and governance

Entries: [2] [3] [4] [18] (4 entries)

- FGA on integration connections [2]; groups [3]; Read-only member role [4]; usage limits [18].

### Area group: Deployment and data path

Entries: [1] [5] [38] [52] [58] [77] [78] [79] (8 entries)

- Connector: outbound-only tunnel [78]; PrivateLink [77]; stop without cutting requests (0.12.0) [1]; telemetry on 443 from 0.11.0 [5]; self-setup of Connector and Processor [38].
- Processor: redaction [79]; 0.4.0 throughput and sizing [52].
- Deployment options: single-tenant SaaS [58].

### Area group: Web app, analytics and UI

Entries: [15] [16] [20] [21] [54] [56] [57] [61] [63] [73] [74] (11 entries)

- Analytics: CSV export [15]; revamped Analytics page [54]; chart style [16].
- Navigation and search: ⌘K [56] and the more capable ⌘K [20]; navigation rail [63].
- Long-session UX: smoother long investigations [21].
- Personal settings: 24-hour time [57]; timezone [61].
- Look and feel: design system and dark mode [74]; login page [73].

### Area group: Customization

Entries: [65] [70] (2 entries)

- Channel management and per-channel settings [65].
- Custom instructions (personal and channel layers) [70].

### Area group coverage check

- Total grouped: 12 + 14 + 5 + 13 + 3 + 5 + 11 + 4 + 8 + 11 + 2 = 88. Each number 1 to 88 appears once in the group list above.
