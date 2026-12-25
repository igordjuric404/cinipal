---
id: M11-01
title: REST base path, error envelope and Retry-After
epic: M11
priority: P1
status: done
size: S
depends_on: []
reqs: [REQ-API-001, REQ-API-002, REQ-API-003, REQ-KNW-084]
---

## Goal
Put every public REST route under one versioned base path and one error shape, with Retry-After sent whenever the body carries retry_after. Later REST tickets inherit this.

## Current state
- `connector/app/main.py` runs a FastAPI app on :8070 (`api = FastAPI()`) with unversioned `GET /healthz`, `GET /events` and `POST /test/slack-action`. Errors use FastAPI's default `{detail: ...}` body from `HTTPException`.
- No error body carries `code` or `retry_after`, and no response sends `Retry-After`.
- `standin/app.py` (`POST /alert`, `GET /incidents`, `POST /archive-old`) has the same default error shape.
- The locked e2e suite reads the :8070 `/events` and `/healthz` routes. They must keep working unchanged (CLAUDE.md, Locked tests).

## Scope
- New `api/` package (FastAPI, control plane, Postgres-backed from M01). Mount point `/api/v1` for sessions, investigations and knowledge files. Event-log routes move to `/api/v0/...` and are marked beta.
- `api/errors.py`: one exception class `ApiError(code, message, retry_after=None, status)` and a fixed enum of the 11 codes: `conflict`, `internal`, `invalid_argument`, `not_found`, `payload_too_large`, `permission_denied`, `precondition_failed`, `resource_exhausted`, `unauthenticated`, `unavailable`, `unsupported_media_type`.
- Exception handlers for `ApiError`, `HTTPException`, request validation errors and unhandled exceptions. Each returns `{"error": {"code", "message", "retry_after"?}}`. Unhandled exceptions return `internal` and do not leak a traceback.
- Status mapping: 400 `invalid_argument`, 401 `unauthenticated` (with `WWW-Authenticate: Bearer`), 403 `permission_denied`, 404 `not_found`, 405 `invalid_argument` (with `Allow`), 409 `conflict`, 412 `precondition_failed`, 413 `payload_too_large`, 415 `unsupported_media_type`, 429 `resource_exhausted`, 500 `internal`, 503 `unavailable`.
- When `retry_after` is set, the handler also sets the `Retry-After` header to the same integer seconds. The same helper is used by the knowledge-file routes (KNW-084).
- Keep the connector's :8070 routes as they are. Do not move or rename `/healthz` or `/events` in this ticket.

## Acceptance criteria
- [x] Every route under `/api/v1` answers with the prefix. The event-log route is served under `/api/v0/` and its response is marked beta.
- [x] An unknown path under `/api/v1` returns 404 with `error.code` = `not_found` and the envelope body (no `detail` key).
- [x] Every error body matches `{"error": {"code": <one of the 11 codes>, "message": <string>}}`, plus `retry_after` only when set.
- [x] A response whose body has `retry_after` has a `Retry-After` header with the same integer value. A response without `retry_after` has no `Retry-After` header.
- [x] A 401 response carries `WWW-Authenticate: Bearer`. A 405 response carries an `Allow` header.
- [x] The unit test asserts that the code enum has exactly 11 members, matching REQ-API-002.
- [x] The connector's `GET :8070/healthz` and `GET :8070/events?channel=` return the same bodies as before this ticket (locked e2e still passes).

## Tests
- Unit (`tests/test_api_envelope.py`, FastAPI TestClient, no network): each status-to-code mapping, `Retry-After` present and absent, 401 and 405 headers, unknown route, unhandled exception returns `internal` with no traceback text.
- `make test` and `make lint` pass. `tests/test_consistency.py` still passes.
- Live check (optional, unlocked): `scripts/api_envelope_check.py` calls the running API with a bad path and a bad key. Run with `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/api_envelope_check.py`.
- No change under `e2e/`, `agent/fixtures/` or `deploy/sim/`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-API-001 | Traversal API base URL shall be `https://api.traversal.com`, with Sessions and Knowledge under `/v1` and event logs under `/v0`. | T |
| REQ-API-002 | Traversal API errors shall use the envelope `{error: {code, message, retry_after}}` with the 11 documented codes. | T |
| REQ-API-003 | Traversal API shall send `Retry-After` whenever the body includes `retry_after`. | T |
| REQ-KNW-084 | Return errors as an envelope with `code`, `message` and optional `retry_after`, and mirror `retry_after` in the `Retry-After` header. | T |

## Notes
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): The base URL. REQ-API-001 (Traversal) uses `https://api.traversal.com` with `/v1` and `/v0`. The epic and REQ-GEN/REQ-MCP use `/api/v1`. This ticket follows the epic: `/api/v1` for sessions, investigations and knowledge, and `/api/v0` for event logs. Confirm the prefix and the public origin (`CINIPAL_PUBLIC_URL`, used by M11-09 and M11-10) before M11-03 starts.
- Waits on decision D7 ([DECISIONS.md](../../DECISIONS.md)): The connector runs on :8070 today and the API is a separate service. Confirm whether `api/` is a new container on its own port, or part of the connector process.
- Cross-epic: the API process reads state from Postgres, which M01 provides. Until M01 exists, the API cannot store anything and only the envelope can be built.
- Soft link: M04-03 (API key Bearer auth on these routes); until then no route checks a key, and M11-02 adds that check.
