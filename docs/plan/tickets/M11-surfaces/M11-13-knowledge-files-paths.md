---
id: M11-13
title: Knowledge files REST: roots, path rules, formats, sizes and list
epic: M11
priority: P1
status: todo
size: M
depends_on: [M11-01, M11-02, M10-01]
reqs: [REQ-KNW-064, REQ-KNW-065, REQ-KNW-066, REQ-KNW-067, REQ-KNW-068, REQ-KNW-069, REQ-KNW-070, REQ-KNW-071, REQ-KNW-072, REQ-KNW-083, REQ-KNW-085]
---

## Goal
Expose the knowledge-file API for the two roots `user_generated/` and `skills/` only, validating path, extension, content type and body size before any write, with a paged list.

## Current state
- No knowledge-file API. `connector/app/main.py` has only `/healthz`, `/events` and `/test/slack-action`.
- KB layout today: `services/`, `runbooks/`, `incidents/` (`docs/knowledge-base.md`, `kb/`). They are copied to the `cinipal-kb` volume by `kb.seed()`.
- `connector/app/kb.py`: `ID_MAX = 48` (runbook ids only). `clean_id` and `_ID_RE` in `save_runbook` already reject control characters and bad segments, so KNW-068 is partly met for runbooks.
- No extension allowlist: runbooks are always `.md`.

## Scope
- Routes: `GET /api/v1/knowledge/files` (list), `GET /api/v1/knowledge/files/{path:path}` (metadata), `GET /api/v1/knowledge/files/{path:path}/content` (download), `PUT /api/v1/knowledge/files/{path:path}` (create or replace), `DELETE /api/v1/knowledge/files/{path:path}`. Writes are in M11-14. This ticket builds the shared validator and the list and metadata routes.
- `validate_knowledge_path(raw)` (one function, used by every route): root must be `user_generated/` or `skills/`, else 400 `invalid_argument` (KNW-066). Total length at most 900 UTF-8 bytes and each segment at most 255 bytes, counted in bytes (KNW-067). Reject control characters (code points below 0x20 and 0x7F), `.` or `..` segments, a leading `/` or `\`, and any backslash (KNW-068). All rejections are 400 `invalid_argument`.
- Formats (KNW-069): allowlist `.md`, `.markdown`, `.txt`, `.csv`, `.tsv`, `.json`, `.yaml`, `.yml`, `.pdf`. Each extension has its accepted Content-Type set (`.md` text/markdown, `.txt` text/plain, `.csv` text/csv, `.tsv` text/tab-separated-values or text/tsv, `.json` application/json, `.yaml`/`.yml` application/yaml, application/x-yaml or text/yaml, `.pdf` application/pdf). An extension not on the list is 400 `invalid_argument` (see Notes).
- Content-Type check (KNW-070, KNW-071): `application/octet-stream` is accepted and the stored type comes from the extension. Any other Content-Type that does not match the extension gives 415 `unsupported_media_type`. A `Content-Encoding` other than identity gives 415.
- Body size (KNW-072): reject with 413 `payload_too_large` when the body is over 10,485,760 bytes. Check `Content-Length` first and count streamed bytes too.
- List (KNW-083): page 1 by default, 50 items per page by default, maximum 100 per page. A `per_page` above 100 is 400 `invalid_argument` (see Notes).
- Exclusions (KNW-085): Wiki content and agent memories are never returned. Today neither exists, so the rule is enforced by the root allowlist and by a test that a memory-like path is refused.
- Auth (KNW-086 via M11-02): personal keys, role member or higher. MCP keys get 401.

## Acceptance criteria
- [ ] A path outside `user_generated/` or `skills/` gets 400 `invalid_argument` on GET and PUT.
- [ ] A path of 900 bytes is accepted and 901 bytes is rejected. A 255-byte segment is accepted and 256 bytes is rejected. Multi-byte characters are counted in bytes (test with a 4-byte emoji).
- [ ] A control character, a `.` or `..` segment, a leading `/`, a leading `\` and any backslash each give 400 `invalid_argument`.
- [ ] An extension not in the allowlist gives 400 `invalid_argument`.
- [ ] A `.md` file sent with `Content-Type: application/octet-stream` is accepted. Its stored type is `text/markdown`.
- [ ] A `.md` file sent with `Content-Type: application/json` gives 415. A `Content-Encoding: gzip` request gives 415.
- [ ] A body of 10,485,760 bytes is accepted. 10,485,761 bytes gives 413 and no file is written.
- [ ] List with no parameters returns page 1 with at most 50 items. `per_page=101` gives 400.
- [ ] An MCP key on any knowledge route gets 401.

## Tests
- Unit (`tests/test_knowledge_paths.py`): validator matrix (length boundaries in bytes, segments, control characters, dot segments, leading slash and backslash, roots).
- Unit (`tests/test_knowledge_media.py`): extension and Content-Type matrix, octet-stream inference, encoding check, body limit boundary.
- Unit (`tests/test_knowledge_list.py`): page size default, max, paging.
- No e2e change. `tests/test_kb.py` (runbook save) must still pass.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-064 | Provide list, get-metadata, create-or-replace, delete and download endpoints for knowledge files. | T |
| REQ-KNW-065 | Restrict the knowledge-file API to two roots, `user_generated/` and `skills/`. | T |
| REQ-KNW-066 | Return `400` (`invalid_argument`) for any path outside the two roots. | T |
| REQ-KNW-067 | Accept paths of up to 900 UTF-8 bytes, with each path segment up to 255 bytes. | T |
| REQ-KNW-068 | Reject paths that contain control characters, `.` or `..` segments, a leading slash, or a backslash. | T |
| REQ-KNW-069 | Accept only the listed extensions, and require the `Content-Type` to match the extension. | T |
| REQ-KNW-070 | Accept `application/octet-stream` and infer the stored type from the extension. | T |
| REQ-KNW-071 | Return `415` when the extension and `Content-Type` disagree or when `Content-Encoding` is not identity. | T |
| REQ-KNW-072 | Return `413` when a request body exceeds 10 MiB (10,485,760 bytes). | T |
| REQ-KNW-083 | Default the list endpoint to page 1 and 50 items per page, with a maximum of 100 items per page. | T |
| REQ-KNW-085 | Exclude Wiki content and agent memories from the knowledge-file API. | T |

## Notes
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): Extension not in the allowlist: the spec does not give a code. This ticket proposes 400 `invalid_argument`. Alternative: 415.
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): `per_page` above 100: reject (400, this ticket) or clamp to 100. The spec says 'maximum of 100 items per page'.
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): The existing `services/`, `runbooks/` and `incidents/` folders are not reachable through this API (KNW-065 allows only two roots). Confirm that is intended, and that runbooks keep their own write path (`runbook.py`).
- Risk: the connector's seed refresh (`.seed-hashes.json`, CLAUDE.md State) must never overwrite files under `user_generated/`. Add a test.
- Risk: the agent mounts the KB read-only (CLAUDE.md). Uploaded skills reach investigations only after the next turn reads them.
- Cross-epic: the knowledge store with versions is M10. PDF files are stored here (KNW-069) but read during investigations only in M10/P2.
