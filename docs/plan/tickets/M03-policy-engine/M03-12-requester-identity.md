---
id: M03-12
title: Requester identity
epic: M03
priority: P1
status: done
size: S
depends_on: [M03-09, M04-02, M04-03, M04-06]
reqs: [REQ-INT-297, REQ-INT-299]
---

## Goal

Every investigation turn runs under a named identity: the person who sent a chat message, or the owner of the API key. An auto-triggered channel investigation has no person requester and is recorded as `source = auto`. The identity is recorded on the turn and carried into the action history as the requester.

## Current state

- Mention turns (`connector/app/flow.py` `on_mention`, line 443, and `_handle_mention`, line 467) run without the sender identity. Only approvals record a Slack user id.
- Auto investigate (`run_incident`, line 188) runs under the implicit connector identity. No named identity object exists.
- No API or MCP surface exists (M11).

## Scope

- Add `requester` to every agent turn input: `{person_id | api_key_owner_id | none, source: slack|auto|api|mcp}`. Passed through `agent_turn` into `input_obj` and recorded in the `agent_started` event.
- Slack mention (INT-297): `event["user"]` becomes the requester. Resolve it to a person row (M04); if unconfirmed, use the Slack id as the requester and mark `identity_confirmed=false`.
- Auto channel investigation: no person is the requester; the turn is recorded with `source = auto` and the connector as the acting identity.
- API and MCP (INT-299): the requester is the API key owner. The routes are M11; this ticket defines the field and the lookup function `requester_for_api_key(key)`.
- The requester is written to `action_history.requested_by_person` or `requested_by_agent` (M03-09).

## Acceptance criteria

- [ ] A Slack mention turn carries the sender's Slack user id as requester (INT-297); a test asserts `input_obj.requester.source == "slack"`.
- [ ] An auto-triggered channel investigation is recorded with `source = auto` and no person requester (test).
- [ ] `requester_for_api_key` returns the key owner; an unknown key returns no requester and the turn is refused (INT-299).
- [ ] The `agent_started` event includes the requester; the locked tests still find `session_id` in it.
- [ ] Every row has `org_id`.

## Tests

- Unit, `tests/test_requester.py` (new): Slack mention identity, auto source, API key owner lookup, refusal for unknown key.
- Unit: `tests/test_judge_and_agent.py` (existing) must still pass.
- No network.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-297 | A Traversal chat-originated investigation shall use the identity of the person who sent the message. | T |
| REQ-INT-299 | A Traversal investigation started through the API or MCP shall use the identity of the API key owner. | T |

## Notes

- Cross-epic: INT-299 needs the REST API and API keys (M11). Only the identity rule is in M03; the routes and keys are not.
- Cross-epic: person rows come from M04 (identity).
- Depends on M03-09 for the requester field in the action history.
- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): For an unconfirmed Slack account (no link yet), should a chat investigation still run? Proposed: yes, as the Slack id, with `identity_confirmed=false`; only approvals need confirmation (M03-11).
- Soft link: M11-02 (API key routes and agent identity on actions); until then only Slack and auto requesters are recorded and API requests are not accepted.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-298 | A Traversal auto-triggered channel investigation shall use the Traversal Chat service account unless an admin has changed the default. | T |
