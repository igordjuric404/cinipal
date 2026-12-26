---
id: M11-14
title: Knowledge files REST: create, replace, delete and download with HTTP semantics
epic: M11
priority: P1
status: done
size: M
depends_on: [M11-13, M10-01]
reqs: [REQ-KNW-073, REQ-KNW-074, REQ-KNW-075, REQ-KNW-076, REQ-KNW-077, REQ-KNW-078, REQ-KNW-079]
---

## Goal
Give knowledge-file writes HTTP concurrency semantics (ETag, If-None-Match for create, If-Match for replace), a delete route, and a download route with the required headers, with one retry before a 409.

## Current state
- `connector/app/kb.py` `save_runbook(base=...)` compares a SHA-256 with the stored file and raises `RunbookChanged` on a mismatch. The SHA works as an ETag, but nothing maps it to HTTP. `base=NEW` writes only when the file is absent.
- No delete in `kb.py`, which only writes. No download route.
- `connector/app/runbook.py` shows a stale-draft message on conflict. There is no retry and no 409.

## Scope
- ETag: the strong ETag is the quoted SHA-256 hex of the stored bytes, `"<hex>"`.
- Create (KNW-073, KNW-075): `PUT` with `If-None-Match: *` on a free path creates the file, returns 201 with `Location` (the metadata URL) and `ETag`. Without `If-None-Match: *` or when the path exists, return 412 `precondition_failed` and write nothing.
- Replace (KNW-074, KNW-075): `PUT` on an existing path needs `If-Match` equal to the current ETag. Match gives 200 with the new `ETag`. Mismatch or missing `If-Match` gives 412.
- Concurrency (KNW-079): the write takes a per-path lock (Postgres row lock from M01). On a conflict, re-read once and retry once. If the conflict remains, return 409 `conflict`.
- Delete (KNW-076): `DELETE` on an existing file in a root returns 204. A missing file, or one hidden by the rules in M11-13, returns 404 `not_found`. Optional `If-Match` mismatch returns 412. A path outside the roots is 400 from the validator (see Notes).
- Download (KNW-077, KNW-078): `GET .../content` with `If-None-Match` equal to the ETag returns 304 with no body. Otherwise 200 with `Content-Disposition: attachment; filename="<basename>"`, `Content-Length`, `ETag`, `Cache-Control: private, no-cache, must-revalidate`, `X-Content-Type-Options: nosniff`, and the stored `Content-Type`.
- Storage: files go to the `cinipal-kb` volume under the root, plus a row in `knowledge_files` (org_id, path, content_type, sha256, size, updated_at, version) from M10. Agents read the volume read-only.

## Acceptance criteria
- [ ] `PUT` without `If-None-Match` on a new path gives 412 and writes nothing.
- [ ] `PUT` with `If-None-Match: *` on an existing path gives 412.
- [ ] Create returns 201 with `Location` and `ETag`. Replace with the right `If-Match` returns 200 with a new `ETag`. A wrong `If-Match` returns 412.
- [ ] Two replaces sent at the same time with the same `If-Match`: exactly one returns 200 and the other 412 (or 409 after the retry). Test with threads.
- [ ] A conflict that persists after the retry returns 409 `conflict`.
- [ ] `DELETE` returns 204, a second `DELETE` returns 404. A deleted file is not listed.
- [ ] `GET .../content` with the current `If-None-Match` returns 304 with an empty body. Without it, returns 200 with all five headers.

## Tests
- Unit (`tests/test_knowledge_http.py`, TestClient, temp directory store and fake repository): create, replace, precondition cases, delete, download headers, 304.
- Unit (`tests/test_knowledge_concurrency.py`): two-thread race on replace, forced conflict to 409.
- No e2e change. `tests/test_kb.py` and `tests/test_faults.py` must still pass.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-073 | Create a file only when `If-None-Match: *` is sent and the path is free; otherwise return `412`. | T |
| REQ-KNW-074 | Replace a file only when `If-Match` equals the current ETag; otherwise return `412`. | T |
| REQ-KNW-075 | Return `201` with `Location` and `ETag` on create, and `200` with `ETag` on replace. | T |
| REQ-KNW-076 | Return `204` on successful delete and `404` when the path is missing or hidden. | T |
| REQ-KNW-077 | Return `304` with no body on download when `If-None-Match` matches the current ETag. | T |
| REQ-KNW-078 | Send download headers `Content-Disposition`, `Content-Length`, `ETag`, `Cache-Control: private, no-cache, must-revalidate` and `X-Content-Type-Options: nosniff`. | T |
| REQ-KNW-079 | Return `409` when a concurrent write or delete still conflicts after one retry. | T |

## Notes
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): A DELETE on a path outside the roots: KNW-066 says 400 for any path outside the roots, and KNW-076 says 404 for a missing or hidden path. This ticket treats the validator's 400 as first. Confirm.
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): What counts as 'hidden' in KNW-076? Proposed: a file in the roots that the list hides (for example a file in a future Wiki or memory area). Confirm.
- Cross-epic: the version history is M10 (knowledge store with versions). Until M10 exists, each replace overwrites the file and keeps only the current ETag.
