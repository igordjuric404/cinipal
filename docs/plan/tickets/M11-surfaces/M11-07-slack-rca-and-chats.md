---
id: M11-07
title: Slack /rca command and standalone chats with escalation
epic: M11
priority: P1
status: todo
size: S
depends_on: [M11-03, M11-05, M05-01, M04-02, M01-01]
reqs: [REQ-SLK-005, REQ-WF-137, REQ-WF-138]
---

## Goal
Let a person run `/rca` in an alert thread to start an on-demand investigation, and store standalone chats owned by a person or the organization that can be escalated to a deep investigation.

## Current state
- No `/rca` command. `slack/cinipal.manifest.yaml` has no `features.slash_commands` section.
- No chat object. Q&A exists only as Slack threads (`flow.py` `answer_question`). No standalone chat, no ownership, no sharing.
- No alert table yet. Alerts arrive only as Grafana webhooks at `standin/app.py` `POST /alert`.

## Scope
- Manifest: add the `/rca` slash command. Handler `@app.command("/rca")` in `connector/app/flow.py` (or a new `slack_commands.py`).
- In an alert thread (thread parent matches a row in the M05 `alerts` table): create one investigation with `source` = parent text and `alertId` set (M11-03 service), and reply in the thread with the link. A second `/rca` in the same thread returns the existing running investigation (see Notes).
- Outside an alert thread: ephemeral help text, no investigation created.
- Table `chats` (org_id, id, owner_type `me|organization`, owner_user_id nullable, share_token nullable, title, origin `slack|web|api|mcp`, investigation_id nullable, created_at). Me chats are visible to the owner only. Organization chats are visible to all org members, and can be shared by link (`share_token`).
- `POST /api/v1/chats/{id}/escalate` (WF-138): create an investigation linked to the chat (`chats.investigation_id`). Idempotent: a second call returns the same investigation. The web 'Deep Investigation' button is M04 and only calls this route.

## Acceptance criteria
- [ ] Manifest lists `/rca`. `/rca` in an alert thread creates one investigation and replies with its link.
- [ ] `/rca` outside an alert thread returns the ephemeral help and creates no investigation (test counts investigation rows).
- [ ] A me-chat is 404 for another member. An organization chat is visible to every member. A share token opens an organization chat and not a me-chat.
- [ ] Escalate creates an investigation and sets `chats.investigation_id`. A second escalate returns the same investigation id.

## Tests
- Unit (`tests/test_chats.py`): visibility matrix, share token, escalate idempotency.
- Unit (`tests/test_slash_rca.py`): thread detection against a fake alert table, help path, dedupe path, link in reply.
- No e2e change.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-SLK-005 | Resolve shall start an on-demand investigation when `@Resolve /rca` is posted in an alert thread. | R |
| REQ-WF-137 | Resolve chats are owned by Me or by the Organization, and an Organization chat is shareable by link or by pinning to a team. | R |
| REQ-WF-138 | Resolve escalates a standalone chat to a deep investigation via Deep Investigation or /rca. | R |

## Notes
- Waits on decision D20 ([DECISIONS.md](../../DECISIONS.md)): A second `/rca` in the same alert thread. This ticket proposes returning the running investigation (dedupe). The spec says only 'starts an on-demand investigation'. Confirm.
- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): Who may share an organization chat, any member or admins only?
- Cross-epic: the alert thread test depends on the M05 alert table. Chat sign-in ownership depends on M04.
- Soft link: M04-12 (Deep Investigation button, which only calls the escalate route); until then escalation is reachable through the route alone.
