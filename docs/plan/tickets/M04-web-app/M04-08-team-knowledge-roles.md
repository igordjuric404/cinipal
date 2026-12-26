---
id: M04-08
title: Knowledge roles and org-wide sources
epic: M04
priority: P1
status: done
size: M
depends_on: [M04-02, M02-03]
reqs: [REQ-KNW-017, REQ-KNW-094]
---

## Goal

Give knowledge rights by the org role: every Member can browse and edit knowledge and review memory proposals, and an
Admin manages knowledge across the org. External sources stay org-wide, set by an Admin.

## Current state

- No knowledge roles in the code (`docs/product/gaps/05-knowledge-learning-gaps.md` E2).
- Knowledge today is the read-only `kb/` seed (`kb/incidents`, `kb/runbooks`, `kb/services`) copied into the
  connector volume (CLAUDE.md State). No browse view and no edit by people.
- External sources are configured globally in `.env` (CLAUDE.md Gotchas, `connector/compose.yml`).
- Memory proposals are approved by any non-bot Slack user (`connector/app/runbook.py` `human()`).

## Scope

- `knowledge_rights(user)` → `write` for a Member, `admin` for an Admin; the rights are checked by the M04-02 `require()` helper.
- Memory proposal review (REQ-KNW-094): any Member or higher can approve in the web app. The Slack approve
  button path uses the same rule via the M04-06 mapping.
- External sources stay org-wide: an Admin sets which external sources investigations may use (org settings).
- Web page: Knowledge list for every Member or higher. The editor itself is M10.

## Acceptance criteria

- [ ] `knowledge_rights` returns `write` for a Member and `admin` for an Admin.
- [ ] A Member gets write on knowledge (KNW-017); an Admin gets admin on all knowledge.
- [ ] Changing the external source list is refused with 403 for a Member and allowed for an Admin.
- [ ] A Member approving a memory proposal from the web app is recorded with the user id (KNW-094).

## Tests

- Unit tests in `tests/`: `knowledge_rights` table (role), 403 matrix for knowledge and source endpoints (fake principals). No network.
- Integration test `control/tests/test_knowledge_roles.py` (new folder) with one Admin and one Member.
- No locked change; the existing kb seed copy (`connector/app/kb.py`) keeps working.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-017 | Let every member with the Org member role or higher browse and edit team-written knowledge. | T |
| REQ-KNW-094 | Let any Org member or higher review memory proposals. | T |

## Notes

- Priority P1 for both.
- Cross-epic: the knowledge store, `CINIPAL.md` and memory proposals are M10 (Knowledge v2). This ticket adds
  roles only; the editor and memory store are M10.
- Team level excluded (no enterprise features).

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-002 | Let team admins create, edit and manage members of a team's knowledge; team members see the content but cannot change it. | R |
| REQ-KNW-018 | Exclude read-only members and setup-only users from the knowledge bank. | T |
| REQ-KNW-034 | Configure external sources per team, not for the whole organisation. | R |
| REQ-KNW-187 | Restrict knowledge administration to team admins for their own teams and org admins for every team. | R |
