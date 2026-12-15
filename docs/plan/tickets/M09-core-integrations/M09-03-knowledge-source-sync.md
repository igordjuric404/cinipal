---
id: M09-03
title: Knowledge source sync engine
epic: M09
priority: P1
status: todo
size: M
depends_on: [M09-01]
reqs: [REQ-KNW-025, REQ-KNW-026, REQ-KNW-027, REQ-KNW-028, REQ-KNW-029, REQ-KNW-031, REQ-KNW-032]
---

## Goal

Turn the startup-only copy of `kb/` into a per-source sync engine: an initial sync when a source is added, a recurring
sync, a manual sync, a status record per run, file-level removal and a `.md`-only filter. Imported documents are read-only.

## Current state

- `connector/app/kb.py` `seed()` (line 86) copies missing files from `kb/` into the `cinipal-kb` volume and refreshes files
  nobody edited, using `.seed-hashes.json` (`SEED_HASHES`, line 56). It never deletes, copies every non-dot file of any
  type, and walks all depths with `os.walk`.
- `connector/app/main.py` line 153 calls `kb.seed()` once per connector start and prints the result. No schedule, no manual
  sync, no status record.
- `connector/compose.yml` mounts repo `kb/` read-only as the seed. Runbook ids are checked (`clean_id`, `_ID_RE` in `kb.py`);
  no source path is checked yet.
- `connector/app/runbook.py` writes runbooks, so the in-app editor is the write path that must refuse imported documents.

## Scope

- Tables (M01 migrations, `org_id` on every row):
  - `kb_sources`: `id`, `org_id`, `kind` (`local_seed` or `github`), `connection_id` (nullable, the M09-01 connection),
    `root_path`, `include` (default `["*.md"]`), `exclude`, `team_id`, `interval_s`, `created_at`.
  - `kb_sync_runs`: `id`, `org_id`, `source_id`, `started_at`, `finished_at`, `status` (`ok`, `partial`, `failed`),
    `added`, `updated`, `removed`, `skipped_non_md`, `error` (redacted through M06), `last_success_at` (on the source).
  - `kb_documents`: `id`, `org_id`, `source_id`, `path`, `sha256`, `origin` (`imported` or `edited`), `deleted_at` (tombstone),
    `last_seen_run_id`.
- Sync algorithm: list files under `root_path` at any depth (REQ-KNW-031); keep only names matching `include` and not `exclude`;
  count the rest as `skipped_non_md` without failing (REQ-KNW-029); diff against `kb_documents`; write added and changed files;
  for a file no longer in the source, set `deleted_at` and remove it from the volume in the same run (REQ-KNW-027).
- Imported documents (`origin = imported`) are overwritten at the next sync (REQ-KNW-028). `runbook.py` `save_runbook`
  refuses to save over an imported path, so the in-app editor cannot make a change that the next sync would undo.
- Local seed stays as it is for `kb/`: `local_seed` sources never overwrite a file a person changed. This ticket does not change that rule.
- Triggers: initial sync on create; recurring sync from the M01 job queue every `interval_s`; manual sync function
  `start_sync(source_id)` (REST route in M11). Each start writes a `kb_sync_runs` row (REQ-KNW-025, REQ-KNW-026).
- Status view data: last successful refresh (`last_success_at`) and failed runs per source, as a query function (REST in M11).
- Path check (REQ-KNW-032): `root_path` with a `..` segment is refused at create and again at each sync, after normalising.
  Symlinks are not followed.

## Acceptance criteria

- [ ] Creating a source starts an initial sync; a recurring job runs at `interval_s`; `start_sync` starts one immediately (REQ-KNW-025).
- [ ] Each run records status, counts and error; a failed run shows the redacted error and `last_success_at` keeps the last good time (REQ-KNW-026).
- [ ] A file deleted or moved in the source is removed from the KB volume at the next sync and its document row gets `deleted_at` (REQ-KNW-027).
- [ ] An edit made in the app to an imported document is overwritten at the next sync, and the editor refuses to save it (REQ-KNW-028).
- [ ] Non-`.md` files are skipped and counted; the run still ends `ok` (REQ-KNW-029).
- [ ] `.md` files at depth 4 under `root_path` are imported (REQ-KNW-031).
- [ ] A `root_path` containing `..` is refused at create and at sync; a symlink to outside the root is not followed (REQ-KNW-032).
- [ ] The local seed still never overwrites a file a person changed (`.seed-hashes.json` behaviour kept).

## Tests

- Unit (`tests/test_kb_sync.py`, new file): temp-dir fixtures for add, change, delete, move, non-md files, depth 4, `..`,
  symlink. Existing `tests/test_kb.py` must stay green.
- No network. No e2e change; the locked tests are not edited.
- `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-025 | Run an initial sync when an external source is added, then a recurring sync, with a manual sync action. | R |
| REQ-KNW-026 | Show sync status and last successful refresh for each external source, and show failed syncs. | R |
| REQ-KNW-027 | Remove an imported document from Resolve at the next sync when its source file was moved or deleted. | R |
| REQ-KNW-028 | Overwrite any in-Resolve edit to an imported document at the next sync. | R |
| REQ-KNW-029 | Import only `.md` files by default and skip other file types without failing the sync. | R |
| REQ-KNW-031 | Walk all `.md` files at any depth under the configured directory. | R |
| REQ-KNW-032 | Reject a source path that contains `..`. | R |

## Notes

- Built before M09-04 (GitHub) so that GitHub is one more `kind`, not a second sync path.
- Question: Default recurring interval for a source (proposal: 15 minutes for `github`, 1 hour for `local_seed`). **Default (applies unless the owner objects):** 15 min for `github`, 1 h for `local_seed`.
- Question: Behaviour when a source's connection is later disconnected: pause the source, or keep the last copy? Proposal: pause, keep the copy. **Default (applies unless the owner objects):** pause the source and keep the last copy.
- Cross-epic: REQ-KNW-034 (team scope) is not in M9 items; `team_id` is stored here so it can be enforced later. REQ-KNW-022 (GitHub, team scope) is M09-04.
- Cross-epic: REQ-KNW-030 (`SKILL.md` as skill) is not in M9 items (skill store is M10).
