---
id: M01-01
title: Postgres state store with org-scoped schema and step ledger
epic: M01
priority: P0
status: done
size: M
depends_on: []
reqs: [REQ-ENG-131, REQ-ENG-138, REQ-ENG-066]
---

## Goal

Create the Postgres state store that holds sessions, proposals, events and a durable ledger (messages, evidence, analysis, sandbox assignment), every row scoped by `org_id`, so that any worker can read the state needed to resume an investigation.

## Current state

- `connector/app/eventlog.py`: `EventLog` appends one JSON object per line to `/data/events.jsonl` (volume `connector-data`) and keeps an in-memory index. `add()` writes no `org_id` and no id.
- `connector/app/flow.py` `restore()` (about line 68): rebuilds `self.sessions` from the last `agent_started.session_id` and `self.asked` from `ask_received`/`ask_outside`.
- `connector/app/flow.py` `run_incident()` (about line 216): proposals are `"prop-" + uuid4` and stored in `self.proposals` (memory only, about line 224).
- `agent_finished` carries an `ok` flag only (`flow.py` about lines 406 and 417). No session status enum.
- Evidence is kept as the `root_cause_posted` event's `result` (`flow.py` about line 214) and served by `GET :8070/events`. Not queryable across incidents.
- Session volumes `cinipal-agent-state-<channel id>` hold the agent sandbox (see `connector/app/agent.py` `docker_command`).
- No Postgres service exists anywhere in the repo.

## Scope

- Add a `postgres` service (16.x) to a new `db/compose.yml`, included from the root `docker-compose.yml`. Bind `127.0.0.1:5432` only. Volume `cinipal-pg`. Credentials from the root `.env` (never committed). Health check with `pg_isready`. `make up` waits for it.
- Migrations as plain SQL files in `db/migrations/NNNN_name.sql`, applied at connector start by a small runner in `connector/app/store/migrate.py`. Applied versions recorded in `schema_migrations`.
- Tables (all with `org_id uuid NOT NULL`, indexed on `(org_id, ...)`):
  - `orgs(id, name, created_at)`; a single seed org `default` for the self-hosted install.
  - `investigations(id, org_id, owner_id, status, created_at, updated_at, closed_at)`. M01 assigns an ID to every investigation independently of any Slack channel. Map Slack threads by `(org_id, slack_channel_id, thread_ts)` and alerts by their org-scoped alert record ID to that investigation. A channel alone is not an identity.
  - `sessions(id, org_id, investigation_id, agent_session_id, status session_status, updated_at)` where `session_status` is the enum `running | idle | follow_up_running | failed | cancelled`.
  - `proposals(id text primary key, org_id, investigation_id, slack_channel_id, slack_ts, action, target, params jsonb, reason, state, created_at, decided_by, decided_at)`. `id` keeps the `prop-` format.
  - `events(id uuid primary key, org_id, investigation_id, ts, type, data jsonb)`. The `id` is added here (see M01-05).
  - `ledger_entries(id bigserial, org_id, investigation_id, step_run_id null, kind ledger_kind, payload jsonb, created_at)` where `ledger_kind` is `message | evidence | analysis | sandbox`. Evidence rows also go to `evidence(id, org_id, investigation_id, source, query_text, range_start, range_end, result_hash, result jsonb, created_at)`; the query-recording path is M02's, this table is the shared read point.
  - `sandboxes(id, org_id, investigation_id, volume_name, created_at)`: the assignment of a sandbox volume to an investigation.
- Store API in `connector/app/store/`: repository functions only (`investigations.py`, `sessions.py`, `proposals.py`, `events.py`, `ledger.py`). No raw SQL in `flow.py`, `judge.py` or `runbook.py`.
- Session status transitions enforced in `connector/app/store/sessions.py` (for example `failed` and `cancelled` are terminal for a follow-up; `running -> idle | failed | cancelled`).
- Replace the file reads in `restore()`: sessions, proposals and mentions come from Postgres. Proposals load as `pending` (or `ended`) so an Approve button works after a restart.
- `EventLog.add()` and `EventLog.get()` keep their signatures and write to `events`. `GET :8070/events` returns the same JSON fields as today.
- Legacy state import is a separate cut-over in M01-06, after redaction is available.

## Acceptance criteria

- [x] `make up` starts `postgres`, waits for it to be healthy, and the connector applies the migrations at start.
- [x] The migration test (see Tests) finds `org_id NOT NULL` on every table except `schema_migrations`.
- [x] `session_status` has exactly the five values `running, idle, follow_up_running, failed, cancelled`; an invalid transition raises an error (unit test).
- [x] A pending proposal written before a connector restart is still `pending` after it, and its Approve click reaches the executor (`scripts/state_check.py`).
- [x] A ledger row of each kind (`message`, `evidence`, `analysis`, `sandbox`) can be written by one store client and read by a second, separate client with the same `org_id` (unit test with two clients on one database).
- [x] Evidence rows are readable by `investigation_id` and by source across investigations within one org; rows of another org are not returned.
- [x] Two simultaneous threads in one Slack channel map to distinct investigations; their owners, evidence, cancellation and resume do not cross threads.
- [x] `GET :8070/events?channel=<id>` returns the same fields as before (`ts`, `incident_id`, `type`, `data`), checked by the locked e2e suite.

## Tests

- Unit tests in `tests/` (no network, no Postgres): session transition table, the `org_id` column list in the migration files (parsed from SQL), repository functions against an in-memory fake with the same interface.
- New unlocked script `scripts/state_check.py` (run with `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/state_check.py`, as in CLAUDE.md): real Postgres; checks two-client ledger read, org isolation, restart restore of a pending proposal, and migration idempotency.
- Locked e2e (`e2e/`, `agent/fixtures/`) is not changed. Run `make e2e` once after the change to confirm.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-131 | The system shall store message history, evidence, analysis results and sandbox assignment in a durable ledger that any worker can read to resume. | T |
| REQ-ENG-138 | The system shall persist each investigation session's status as one of running, idle, follow_up_running, failed or cancelled. | T |
| REQ-ENG-066 | The system shall use a shared evidence layer that outlives one session and is readable by agents and engineers. | R |

## Notes

- Blueprint rule 4: every row has `org_id`, and every state the Slack buttons need lives in Postgres. Proposals in memory are the gap this ticket closes.
- Cross-epic: M02 (evidence ledger with query, range and result hash, connector plugins, encrypted credential store), M04 (web app reads the same tables), M06 (audit log), M07 (investigation core).
- Question: Confirm the Postgres version and that the root `.env` may hold the database password in this install. **Default (applies unless the owner objects):** pin Postgres 16; allow the DB password in `.env` for this single install.
- Partial evidence today is in the event log (`root_cause_posted.result`); the migration must keep those results readable.
