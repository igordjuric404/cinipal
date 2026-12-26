---
id: M15-02
title: Session owner and admin checks
epic: M15
priority: P1
status: done
size: M
depends_on: []
reqs: [REQ-ENG-139, REQ-ENG-023]
---

## Goal

Make the identity that owns an investigation session the only one allowed to send its follow-ups (API and MCP follow-ups, and personal chats), and make trigger registration, viewing and deletion admin-only. Incident-channel mentions are not gated here (see Notes).

## Current state

- `connector/app/flow.py`: `Flow.__init__` keeps `self.sessions` keyed by channel id only. `restore()` rebuilds it from `agent_started` events. No owner is stored.
- `flow.py` `on_mention` and `_handle_mention` (around lines 443 and 467) accept a mention from any user. The mention's `user` is recorded in the `ask_received` event, but it is never compared with an owner.
- There is no user, role or team table. Roles come from M04 (Admin, Member, Read-only), which does not exist yet.
- No trigger registration exists in the repo. The closest code paths are `main.py` `on_channel_created` and the judge button in `connector/app/judge.py`.

## Scope

- Store the session owner: a `sessions` table (M01) with `session_id`, `org_id`, `channel_id`, `owner_user_id` (Slack id, or the M04 user id once it exists), `started_by` ("alert", "human", "api"). Until M01 lands, write `owner_user_id` into the `agent_started` event and read it back in `restore()`.
- Follow-up gate: a function `can_follow_up(session, actor)` in a new module `connector/app/access.py`. It is called by the REST follow-up route and the MCP follow-up tool (M11), and by any personal chat (ENG-140). Denial returns 403 and writes a `follow_up_denied` event.
- Trigger gate: `require_role(actor, "admin")` used by every trigger register, list and delete path. Until M04 lands, the admin list comes from an env key `CINIPAL_ADMIN_SLACK_IDS` (new key, documented in `connector/README.md`) and is removed when M04 roles exist.
- Owner of an alert-started session: no human owner. Only admins can follow up on it (see QUESTION in the epic).
- Denials are written to the event log with the actor id and the action, never with tokens (`messages.redact` applies).

## Acceptance criteria

- [ ] A follow-up from a user who is not the session owner, on an API or MCP session, returns 403 and starts no agent turn.
- [ ] The owner's follow-up is accepted and behaves exactly as today.
- [ ] The owner id is stored with the session and is rebuilt by `restore()` after a connector restart.
- [ ] A mention in an incident channel is not refused by this check (answered as REQ-WF-046 requires; see M15-03).
- [ ] Trigger register, list and delete return 403 for a non-admin and succeed for an admin (REQ-ENG-023).
- [ ] Every denial writes an event with actor, action and time; a test asserts no token appears in it.
- [ ] Interim admin list is read from `CINIPAL_ADMIN_SLACK_IDS`; the ticket notes name the M04 change that removes it.

## Tests

- New unit tests `tests/test_access.py`: `can_follow_up` and `require_role` with owner, non-owner, admin, member, and an alert-started session. No network.
- New unit test: `restore()` rebuilds `owner_user_id` from a fixture events file written to a temp dir.
- No e2e change. Optional live check in `scripts/owner_check.py` (unlocked), run with the compose mount pattern in `CLAUDE.md`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-139 | The system shall require the identity that owns a session to send its follow-ups. | T |
| REQ-ENG-023 | The system shall restrict Slack trigger registration, viewing and deletion to organization admins. | T |

## Notes

- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): confirm that REQ-ENG-139 does not gate incident-channel mentions. REQ-WF-046 says every mention in an incident channel is answered regardless of settings, and the spec's follow-up rule (ENG-139 context) is about sessions started outside the plugin or MCP. Build the gate only for API, MCP and personal chats until this is confirmed.
- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): may an admin follow up on another person's session? The spec is silent. Default in this ticket: no, unless the admin owns it.
- Depends on M04 for roles and M11 for the REST and MCP follow-up routes. Until M11 lands, the gate is a function with tests and no route.
- Cross-epic: REQ-ENG-023 is an E12 (governance) requirement; this ticket keeps it because the master epic assigns it to M15.
- Soft link: M01-01 (sessions table); until then owner_user_id is written into the agent_started event, as above.
- Soft link: M04-02 (roles for the trigger gate); until then the admin list comes from CINIPAL_ADMIN_SLACK_IDS, as above.
- Soft link: M11-04 (REST follow-up route) and M11-10 (MCP follow-up tool); until then the gate is a function with tests and no route.
