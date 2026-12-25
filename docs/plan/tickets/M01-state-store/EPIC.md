---
id: M01
title: State store and durable runs
phase: 1
priority: P0
status: todo
depends_on: []
---

## Goal

Move investigation state out of the connector's files and memory into Postgres (every row carries `org_id`), and run each investigation loop and background task as a durable, resumable workflow with a step ledger, so that a restart or a second worker can resume work without losing proposals, sessions or evidence.

## Why

Gap areas: ENG E1 (Platform base: durable runs, ledger, read-only tool layer), VIS E1 (Event store and audit schema), WF E1 (state for workflows). Today the connector keeps the event log in `events.jsonl`, sessions are rebuilt from it at start, pending fix proposals live only in memory (`self.proposals` in `connector/app/flow.py`), and each turn runs in a single-process per-channel `ThreadPoolExecutor` (`channel_queue` in `flow.py`). See `docs/product/gaps/03-investigation-engine-gaps.md` (E1) and `docs/product/gaps/08-visibility-commercial-gaps.md` (E1).

## Child tickets

| id | title | priority | size | depends_on | req count | build order |
|---|---|---|---|---|---|---|
| M01-01 | Postgres state store with org-scoped schema and step ledger | P0 | M | [] | 3 | 1 |
| M01-02 | Durable investigation workflow and step records | P0 | M | [M01-01] | 2 | 2 |
| M01-03 | Per-call retry and timeout for model and tool calls | P0 | S | [M01-02] | 1 | 3 |
| M01-04 | Durable background tasks across restarts | P0 | M | [M01-01, M01-02, M01-06] | 1 | 4 |
| M01-05 | Audit events with event and proposal ids, split from history | P1 | M | [M01-01, M06-01] | 4 | 5 |
| M01-06 | Redacted legacy state import | P0 | S | [M01-01, M06-01, M06-02] | 0 | 6 |

Total: 11 requirements (P0: 5, P1: 6 counting VIS-045, VIS-048, VIS-050, VIS-051, ENG-066, ENG-138).

## Exit criteria

- [ ] Postgres runs as a compose service on `127.0.0.1` only; every table has `org_id NOT NULL`.
- [ ] Proposals, sessions, events and the step ledger are stored in Postgres; no pending fix proposal is memory-only.
- [ ] An investigation loop runs as a durable workflow: a second process can claim it and replay its step history.
- [ ] A retry of a safe partially completed step first deletes that step's written rows; an uncertain write is reconciled, not replayed.
- [ ] Each model call and each tool call has its own retry policy and timeout.
- [ ] A background task (verify waiting for approval) survives a connector restart and resumes on the same sandbox volume and session.
- [ ] Audit events carry an event id and the proposal id; audit rows hold no tool content, results or reasons.
- [ ] Locked e2e suite stays green (`GET :8070/events` keeps its response shape).
- [ ] `make test` and `make lint` pass.

## Out of scope

- Worker wake on signals and timers, schedules and their expiry (REQ-ENG-132 to 135): M15.
- Context management per step (REQ-ENG-137): M07.
- Audit query API, pagination, 30-day retention and SIEM export (REQ-VIS-046, 047, 049): M06 and M20.
- Full evidence ledger with query, range and result hash (M02); this epic only creates the shared evidence table and its readers (REQ-ENG-066).
- Session ownership and follow-up rules (REQ-ENG-139, 140): M11 and M12.

## Risks and open questions

- Decision D4 / D25 ([DECISIONS.md](../../DECISIONS.md)): Postgres-backed durable execution uses **DBOS Python** (MIT) on the existing Postgres instance (covering M01-02 durable steps, M01-04 background tasks and crash recovery, and M15-05 schedules). Cinipal keeps its own evidence ledger and the never-redispatch-an-unknown-write rule on top.
- D21: M01-06 imports legacy events once with redaction, verifies counts, and moves the raw file out of the app's data directory.
- The locked e2e suite reads the connector's `GET /events` (`e2e/lib/services.py`, `e2e/lib/transcript.py`). The DB-backed read must return the same JSON fields. `e2e/` is locked and must not be edited.
- Changing the turn runner affects `agent/` containers; `make build` is needed after edits to prompts or schemas.
