---
id: M04-06
title: Slack actor identity and inbound checks
epic: M04
priority: P1
status: done
size: M
depends_on: [M01-01, M04-02]
reqs: [REQ-DEP-214, REQ-GOV-212]
---

## Goal

Tie every Slack action to a person in the org and check it. A Slack user is mapped to an org user by a verified
email or an explicit link; a follow-up belongs to the session's
owner; bots never click Approve; and the Slack handlers refuse calls that were not sent by Slack.

## Current state

- The connector uses Slack Socket Mode with the app token (`connector/app/main.py`). There is no inbound HTTP
  endpoint for Slack events, so no signing check exists.
- `POST /test/slack-action` (`connector/app/main.py` line 130) is open when `E2E_TEST_HOOKS=1`, and is the only test hook.
- `connector/app/flow.py` `on_click` (line 304) refuses bots (`is_bot`, line 323) and `USLACKBOT`; any other
  Slack user can approve.
- `connector/app/flow.py` `on_mention` (line 443) lets any channel member @mention the bot and continue the
  incident session. No ownership check.
- `connector/app/runbook.py` `human()` (line 341) is the same bot-only check for runbook buttons.

## Scope

- Table `slack_identities` (`org_id`, `slack_team_id`, `slack_user_id`, `user_id`, `linked_by`, `linked_at`,
  `verified_email`). A link is created by `users.info` email match on first use when the email domain is
  allowed for the org, or by an explicit link flow: the Slack user gets a one-time code in the web app (sign-in
  required), enters it in Slack with `/cinipal link <code>`.
- Connector side: a call from the connector to the control API (`control/api/slack_actor.py`) with the Slack
  user id, returns the mapped principal, role and whether the Slack user is a bot. The connector caches nothing
  beyond the request.
- `on_click` (approve, deny, runbook buttons): reject with an ephemeral "sign in to approve" message when the
  Slack user has no mapping, is a bot, or is not allowed to approve (approval rule itself in
  M04-07). The approval happens only after the mapping check.
- `on_mention` and `ask` in incident channels: follow-up requires
  the requesting identity to own the session: `sessions.owner_user_id` must match; otherwise the reply says a new
  session is needed ("Send in new session" behavior is M11).
- Inbound check for the test hook: `POST /test/slack-action` keeps its gate (`E2E_TEST_HOOKS=1`) and additionally
  requires a `X-Cinipal-Test-Token` header matching a secret from the test compose file. Without the header: 404.
  This leaves the locked `e2e/` scripts unchanged only if they already send the token; if they do not, see Notes.
- Teams is not built here (M18). The DEP-214 requirement for Teams is out of scope and recorded as such.

## Acceptance criteria

- [ ] A Slack user with no mapping clicking Approve gets an ephemeral "not linked" message; the proposal stays pending.
- [ ] A bot click is refused (existing behavior kept, with a test).
- [ ] A second Slack user @mentioning the bot in an incident channel does not continue another user's session; the reply names the owner and offers a new session.
- [ ] `POST /test/slack-action` returns 404 when `E2E_TEST_HOOKS` is unset and when the test header is missing.
- [ ] The connector's call to the control API carries the Slack user id, and the control API rejects the call without the connector's service key (401).
- [ ] No Slack user id is logged in plain form beyond the existing redaction rules (M06 covers the audit path).

## Tests

- Unit tests in `tests/`: mapping resolution (email match, explicit link, no link), bot refusal,
  session ownership check, test-hook gate with and without header. Fake Slack client; no network.
- Existing connector tests (`tests/`) must keep passing; any test that posts to `/test/slack-action` needs review.
- New check `control/tests/test_slack_actor.py` (not locked).
- Locked tests: `e2e/` happy-path and strict scripts call `/test/slack-action`. The change must not break them. If the
  locked scripts do not send the new test header, the header check is off in the e2e compose (`E2E_TEST_HOOKS=1`
  alone keeps the old behavior) and this is raised as QUESTION below. Do not edit `e2e/`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-214 | Traversal Slack and Teams apps shall verify inbound requests (Slack signature; Microsoft-signed tokens). | T |
| REQ-GOV-212 | A Traversal follow-up shall require the requesting identity to own the session; another account shall not take over the follow-up. | T |

## Notes

- REQ-DEP-214 says "Slack signature". Socket Mode does not send signed HTTP, so the Slack check here is the mapping
  and the app-token origin. The signature check applies only if an HTTP Events endpoint is added (M11). The Teams
  half belongs to M18.
- Cross-epic: REQ-GOV-212 touches the follow-up flow in M7 and the chat model in M11. This ticket adds the owner check only.
- Waits on decision D5 ([DECISIONS.md](../../DECISIONS.md)): The locked e2e scripts drive `/test/slack-action`. Do they send any header today? If not, the new
  `X-Cinipal-Test-Token` gate breaks them. The owner must choose: keep the gate off in e2e (only `E2E_TEST_HOOKS=1`
  behavior), or accept a change to the locked tests, which this ticket does not do.
- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): Email-domain auto-linking: does the org want it on by default, or explicit link only?
- Approval rules (who may approve, with which rights) are in M04-07.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-SLK-046 | A Traversal read-only member shall not be able to start an investigation from Slack. | T |
| REQ-GOV-053 | Service accounts shall never approve an action. | T |
