---
id: M10-06
title: Skill store, SKILL.md format and validation
epic: M10
priority: P1
status: todo
size: M
depends_on: [M10-01]
reqs: [REQ-KNW-044, REQ-KNW-045, REQ-KNW-046, REQ-KNW-080, REQ-KNW-087, REQ-WF-163, REQ-WF-164, REQ-WF-168, REQ-WEB-024]
---

## Goal

Store skills as `skill-name/SKILL.md` documents with YAML front matter (`name`, `description`), validate them on save with the exact name and length rules, reject invalid or duplicate skills with 400 and 409, and accept supporting files only after `SKILL.md`.

## Current state

- No skills exist. `kb/` holds only `services/`, `runbooks/` and `incidents/` (`kb/` layout in `docs/knowledge-base.md`).
- `connector/app/kb.py` `front_matter()` (about line 156) parses a simple `key: value` header used by incident notes (`runbook:`). It has no list or multi-line support.
- `connector/app/kb.py` `_ID_RE` (`^[a-z0-9][a-z0-9-]*$`) and `ID_MAX = 48` (about line 24) allow double hyphens and cap at 48. `clean_id()` (about line 179) uses them.
- No upload or file API exists for knowledge.

## Scope

- Table `skills(id uuid pk, org_id uuid not null, name text not null, description text not null, body text, tier text, team_id uuid null, status text, created_at, updated_at, unique (org_id, name))`, and a row in `knowledge_documents` with `kind = 'skill'` (M10-01) holding the file path `name/SKILL.md`.
- Validator module `connector/app/skills.py` (new), which is the only place with these rules:
  - `name`: 1 to 64 characters, `^[a-z0-9]+(-[a-z0-9]+)*$` (no leading, trailing or doubled hyphen; REQ-KNW-045, REQ-WF-163).
  - `description`: 1 to 1024 characters (REQ-KNW-046, REQ-WF-164).
  - Front matter: YAML with `name` and `description`; optional `license`, `compatibility`, `metadata` are accepted and kept (A3.2 of the spec).
  - Body: Markdown, up to 10 MB (REQ-WF-168); the request size cap of 10 MiB from the Knowledge Files API applies to the upload body.
- Save path: `skill-name/SKILL.md` is the only file name for the entry file; the upload name is ignored (REQ-WEB-024).
- Errors: 400 for invalid front matter, invalid name or a duplicate `name` inside the org (REQ-KNW-080); 409 when the name is taken by another skill being saved concurrently. The error body uses the envelope `code`, `message`, optional `retry_after` (REQ-KNW-084 shape).
- Supporting files (scripts, references, assets) are stored under `skill-name/` only after `SKILL.md` exists; one request per file (REQ-KNW-087). They are kept but not loaded by M10-07.
- Read path for M10-07: `skills.body(name)` returns the body, and `skills.discovery()` returns `[(name, description)]`.

## Acceptance criteria

- [ ] `name` values `a`, `a-b-c`, `a1`, `ab1-2` pass; `-a`, `a-`, `a--b`, `A`, `a_b`, 65 characters fail (unit table test) (REQ-KNW-045, REQ-WF-163).
- [ ] A description of 1024 characters passes and 1025 fails (REQ-KNW-046, REQ-WF-164).
- [ ] Invalid YAML, a missing `name` or `description`, or a name that differs from the path folder returns 400 (REQ-KNW-080).
- [ ] A second skill with the same name returns 409 (REQ-KNW-080).
- [ ] A body of 10 MB passes; 10 MB + 1 byte fails with 413 (REQ-WF-168).
- [ ] Uploading `notes.md` as a skill is saved as `<name>/SKILL.md` (REQ-WEB-024).
- [ ] A supporting file upload before `SKILL.md` exists returns 409 (REQ-KNW-087).
- [ ] Saving a skill takes effect in the store immediately: `published` at once, no restart (feeds M10-07).

## Tests

- Unit (`tests/test_skills.py`, new): name and description table tests, front matter parsing with lists and quotes, duplicate and conflict handling, body size cap, path rule.
- Unit that `kb.clean_id()` behaviour for runbooks is unchanged (`tests/test_kb.py`).
- No new e2e. Live check (new file `scripts/skills_check.py`, not locked): upload a skill through the API and read it back.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-044 | Store each skill as a `SKILL.md` containing YAML frontmatter with `name` and `description`. | R,T |
| REQ-KNW-045 | Validate a skill name as 1 to 64 characters: lowercase letters, digits and hyphens, with no leading, trailing or consecutive hyphens. | R |
| REQ-KNW-046 | Limit a skill description to 1024 characters. | R |
| REQ-KNW-080 | Return `400` for invalid `SKILL.md` frontmatter or a duplicate skill name, and `409` when the skill name is already taken. | T |
| REQ-KNW-087 | Upload `SKILL.md` before any supporting file in the same skill directory, and upload each supporting file with its own request. | T |
| REQ-WF-163 | A Resolve skill name is 1 to 64 characters of lowercase letters, numbers, and hyphens with no leading, trailing, or doubled hyphen. | R |
| REQ-WF-164 | A Resolve skill description is up to 1,024 characters and is used for discovery. | R |
| REQ-WF-168 | A Traversal skill is Markdown up to 10 MB and is stored as skill-name/SKILL.md; it takes effect on the next investigation. | T |
| REQ-WEB-024 | Traversal Skills shall save uploaded or created files as `skill-name/SKILL.md` and take effect at the next investigation. | T |

## Notes

- REQ-KNW-045 and REQ-WF-163 state the same name rule from two spec files; one validator covers both. REQ-KNW-046 and REQ-WF-164 likewise.
- The 10 MB (UI) and 10 MiB (API) units differ (spec C13). The plan uses 10 MiB = 10,485,760 bytes for both, and notes it.
- The upload HTTP route belongs to the public API (M11, `/api/v1`). Until M11 exists, the route is an internal endpoint in the connector.
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): Is the Knowledge Files API (REQ-KNW-064 to 086, not in M10) the owner of the route and the ETag rules? This ticket assumes M11 or a later ticket adds it.
- Concurrency: a second writer on the same name gets 409 after one retry (REQ-KNW-079 is outside this ticket).
