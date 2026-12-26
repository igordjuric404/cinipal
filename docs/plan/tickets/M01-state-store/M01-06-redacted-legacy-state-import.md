---
id: M01-06
title: Redacted legacy state import
epic: M01
priority: P0
status: done
size: S
depends_on: [M01-01, M06-01, M06-02]
reqs: []
---

## Goal

Move legacy events to Postgres without bringing unredacted history into the new store (D21).

## Scope

- Redact and apply the M06 storage allowlist before persisting any imported payload. Use the same cut-over rules for the open drafts and judge state imported by M01-04.
- Import `events.jsonl` once. Deduplicate using the legacy `(ts, incident_id, type)` key and map rows to their investigation IDs. Verify counts before removing the raw file from the app's data directory; the app must not be able to read the raw file after cut-over.

## Acceptance criteria

- [ ] A synthetic legacy event with a secret is redacted before its first database write.
- [ ] A second run adds no rows; a failed import or count check does not mark cut-over complete.
- [ ] After a verified cut-over, the app cannot read the raw legacy file.
