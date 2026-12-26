---
id: M11-04
title: Sessions REST: idempotent create, follow-ups, concurrency cap and timeout
epic: M11
priority: P1
status: done
size: M
depends_on: [M11-02, M01-04, M07-09]
reqs: [REQ-API-007, REQ-API-008, REQ-API-009, REQ-API-010, REQ-API-012, REQ-ENG-027, REQ-WF-141]
---

## Goal
Give callers a sessions endpoint that creates an investigation session with an idempotency key, continues it with follow-ups, caps running sessions per org, times out stuck investigations after one hour, and returns messages only from the single-session GET.

## Current state
- No session API. Sessions resume internally: `connector/app/flow.py` keeps `self.sessions` (channel id to agent session id), rebuilt from `events.jsonl` at start (line ~74). Nothing is exposed to callers.
- Per-turn timeout is 300 s (`connector/app/agent.py`, `TIMEOUT = AGENT_TURN_TIMEOUT` default 300). On timeout it posts an error. There is no one-hour investigation timeout and no `failed` state.
- Concurrency is one worker per channel (`flow.py` `channel_queue`). There is no org-wide cap and no 429.
- No idempotency key is stored. Channel dedupe is in-memory `seen_channels`.

## Scope
- Table `sessions` (org_id, id, investigation_id, title, status `idle|running|follow_up_running|failed|cancelled`, idempotency_key, created_by_key_id, time_window jsonb, thinking_mode, agent_session_id, created_at, updated_at). Unique `(org_id, created_by_key_id, idempotency_key)`.
- `POST /api/v1/sessions`: requires `input` and `idempotency_key` (max 128 characters). Optional `title` (max 256), `time` (the analysis window) and `thinking_mode` (accepted and stored; allowed values `default`, `lightning`, `auto`, `deep`, `fast`; behaviour is M13). New key gives 201. The same key with the same body gives 200 with the existing session and starts no turn.
- `follow_up_session_id` on the same route continues that session. The caller must own it (else 403 `permission_denied`). The turn resumes the stored `agent_session_id`.
- WF-141: a follow-up whose `time` differs from the session's `time_window` gets 409 `conflict` with the message 'start a new investigation to change the analysis window'.
- Concurrency cap: count sessions in `running` or `follow_up_running` for the org, including follow-ups in flight. At 15 or more, reject with 429 `resource_exhausted`, `retry_after` 30 (config `API_RETRY_AFTER_DEFAULT_S`), and the `Retry-After` header. Cap value from config `API_SESSION_CONCURRENCY_CAP`, default 15.
- Timeout: a sweeper on the M01 scheduler marks any `running` or `follow_up_running` session older than `SESSION_TIMEOUT_S` (default 3600) as `failed`, and writes a session event. The per-turn `AGENT_TURN_TIMEOUT` stays as it is.
- `GET /api/v1/sessions/{id}` returns `messages`. The list route and the POST response never include `messages` (API-012).

## Acceptance criteria
- [ ] POST with no `input` or no `idempotency_key` returns 400 `invalid_argument`. A key of 129 characters returns 400.
- [ ] A new key returns 201. Repeating the same key and body returns 200 with the same session id, and no second agent turn starts (fake agent counts turns).
- [ ] With 15 running sessions (one a follow-up in flight), the 16th request returns 429 `resource_exhausted`, `retry_after` 30, and a `Retry-After: 30` header. When one finishes, the next request succeeds.
- [ ] A session running for more than `SESSION_TIMEOUT_S` is set to `failed` by the sweeper, with one session event. A session under the limit is untouched (fake clock).
- [ ] `GET /api/v1/sessions/{id}` includes `messages`. `GET /api/v1/sessions` and POST responses have no `messages` key.
- [ ] A follow-up on a session owned by another key gets 403 `permission_denied`. A follow-up on the owner's session resumes the same `agent_session_id`.
- [ ] A follow-up with a different `time` gets 409 `conflict` and starts no turn.
- [ ] Session rows survive a process restart (no in-memory dict is the source of truth).

## Tests
- Unit (`tests/test_sessions_api.py`, TestClient, fake repository and fake agent runner): idempotency matrix, 201/200, cap at 15 counting follow-ups, ownership 403, window 409, `messages` omitted on list and POST.
- Unit (`tests/test_session_timeout.py`): the sweeper with an injected clock marks old sessions failed and leaves new ones alone.
- No e2e change. The per-turn timeout and the judge tests (`tests/test_judge_and_agent.py`) must still pass unchanged.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-API-007 | Traversal `POST /v1/sessions` shall require `input` and `idempotency_key` (max 128 characters) and shall accept optional `title` (max 256), `time` and `thinking_mode`. | T |
| REQ-API-008 | Traversal `POST /v1/sessions` shall return 201 for a new session and 200 with the existing session when the idempotency key repeats. | T |
| REQ-API-009 | Traversal Sessions shall allow at most 15 concurrently running sessions per organization, counting follow-ups, and shall return 429 with `retry_after` (default 30) beyond that. | T |
| REQ-API-010 | Traversal investigations shall time out after one hour and move to `failed`. | T |
| REQ-API-012 | Traversal `GET /v1/sessions/{id}` shall be the only Sessions endpoint that returns `messages`. | T |
| REQ-ENG-027 | The system shall continue an existing investigation when a caller passes its session_id as follow_up_session_id. | T |
| REQ-WF-141 | A Traversal follow-up reuses the same session; changing the analysis time window requires a new investigation. | T |

## Notes
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): The spec returns the existing session on a repeated key and says nothing when the body differs. This ticket proposes 409 `conflict` for a different body. Confirm.
- Question: Two timeouts. The 300 s per-turn limit and the one-hour session limit both apply. Confirm that a session may run several turns within one hour. **Default (applies unless the owner objects):** yes; a session may run several turns within one hour.
- Question: `thinking_mode` values come from REQ-API-018 (P2, not in this input). This ticket only accepts and stores them. Depth behaviour is M13. **Default (applies unless the owner objects):** accept and store the values; depth behaviour is M13.
- Cross-epic: the concurrency cap counts sessions. Usage limits and metering are M12 and are separate from this cap.
