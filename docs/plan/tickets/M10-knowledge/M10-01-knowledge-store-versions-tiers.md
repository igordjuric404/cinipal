---
id: M10-01
title: Knowledge store with document versions and durable agent state
epic: M10
priority: P0
status: todo
size: M
depends_on: [M01-01]
reqs: [REQ-KNW-081, REQ-KNW-100]
---

## Goal

Hold knowledge documents in Postgres as versioned rows, org-wide, with file metadata, and move the state that is lost on restart (runbook drafts and pending fix proposals) into the durable store, so that the knowledge set and open approvals survive restarts.

## Current state

- `connector/app/kb.py` `seed()` (about line 86) copies `kb/` into the `cinipal-kb` volume and refreshes files nobody edited, tracked in `.seed-hashes.json`.
- `connector/app/kb.py` `runbook_sha()` (about line 195) is the only metadata: the SHA-256 of runbook bytes. Size, content type, timestamps and an ETag are not exposed.
- `connector/app/kb.py` `save_runbook()` (about line 278) keeps old versions only as files in `runbooks/history/`.
- `connector/app/runbook.py` `DraftStore` (about line 157) keeps drafts in `connector-data/runbook-drafts.json`.
- `connector/app/flow.py` (about line 224) keeps pending fix proposals in `self.proposals`, memory only. After a restart the old Approve buttons do nothing (see `CLAUDE.md`, Gotchas and State).
- Agent working state survives restart only as Docker volumes `cinipal-agent-state-<channel id>` (`connector/app/agent.py` `docker_command`).

## Scope

- Migration `db/migrations/NNNN_knowledge.sql` (M01 runner) adds:
  - `knowledge_documents(id uuid pk, org_id uuid not null, kind text check in (runbook, doc, skill, guidance, memory, upload), path text not null, title text, content_type text, size_bytes integer, sha256 char(64), etag text, source text, status text check in (active, publishing), version integer, created_at, updated_at)`. Unique on `(org_id, path)`.
  - `knowledge_versions(id uuid pk, org_id uuid not null, document_id, version integer, sha256 char(64), body text, created_by, created_at)`. One append-only row per save.
- `kb.seed()` imports each `kb/` file once as a document (idempotent on `sha256`: no new version when the bytes are unchanged).
- The agent still reads `/kb` as files. Each save writes the file to the `cinipal-kb` volume from the database, so the read path for agents is unchanged.
- `kb.metadata(path)` returns path, content type, size in bytes, `sha256` (64 lowercase hex characters, reuse `runbook_sha`), ETag (`"<sha256>"`) and created and updated times (REQ-KNW-081).
- Move `DraftStore` to `knowledge_documents`-backed proposal rows (see M10-03) and move pending fix proposals to the M01 `proposals` table, with `org_id`. Delete the in-memory `self.proposals` as the source of truth. Keep agent session volumes as they are; durable background tasks are M01-04.
- One-time import of `connector-data/runbook-drafts.json` and of `kb/` files on the existing volume.

## Acceptance criteria

- [ ] The migration creates both tables with `org_id NOT NULL`.
- [ ] Running the seed twice creates no duplicate document and no new version when the bytes are unchanged.
- [ ] A save writes one `knowledge_versions` row and sets `knowledge_documents.version`; earlier bytes are still readable.
- [ ] `kb.metadata()` returns all the fields of REQ-KNW-081; `sha256` is 64 lowercase hex characters.
- [ ] After `docker compose restart connector`, an open runbook draft can still be approved and saved, and a pending fix Approve still runs.
- [ ] A connector restart does not change the agent session volume or its session id (REQ-KNW-100).
- [ ] The `cinipal-kb` volume matches the database after each save.

## Tests

- Unit (`tests/test_kb.py`, extended; `tests/test_knowledge_store.py`, new): seed idempotence, metadata fields and SHA format. Use an in-memory repository behind the same interface, so `make test` needs no Postgres.
- Live check (new file `scripts/knowledge_store_check.py`, not locked): against the running Postgres, restart the connector, then confirm a draft and a pending proposal survive. Run as in `CLAUDE.md` (`docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/knowledge_store_check.py`).
- Locked tests (`e2e/`) must stay green; they cover the runbook path. Do not edit them.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-081 | Return file metadata with path, content type, size in bytes, SHA-256 (64 lowercase hex characters), ETag and created and updated timestamps. | T |
| REQ-KNW-100 | Keep background-agent memory, tasks and intermediate files across restarts. | R |

## Notes

- P0: REQ-KNW-100 is the only P0 item in this epic, so this ticket comes first.
- M01 owns the `proposals` table. This ticket adds `kind` values for knowledge rows only.
- Waits on decision D21 ([DECISIONS.md](../../DECISIONS.md)): Keep `kb/` in git as the seed only, with the database as the source of truth after the first start? The plan assumes yes.
- Waits on decision D21 ([DECISIONS.md](../../DECISIONS.md)): Should the one-time import of `runbook-drafts.json` be kept, or are open drafts discarded at cut-over?

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-001 | Provide an org tier and a team tier for every knowledge type, and let team content take priority when both match a query. | R |
