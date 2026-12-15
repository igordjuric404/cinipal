---
id: M03-11
title: Approver rules
epic: M03
priority: P1
status: todo
size: M
depends_on: [M03-03, M04-02, M04-06]
reqs: [REQ-ADM-022, REQ-ENG-120, REQ-ENG-201, REQ-INT-066, REQ-GOV-051, REQ-GOV-047, REQ-INT-301, REQ-SLK-038, REQ-ADM-024]
---

## Goal

Decide who may approve an action: a person with the Admin or Member role, never a bot. A Slack approval runs only when the Slack account is confirmed as that person's; otherwise the approval goes through a web link. PagerDuty actions always need a person.

## Current state

- Bot users are refused in `connector/app/flow.py` `on_click` (line 323: `user.get("is_bot") or user_id == "USLACKBOT"`). Any other workspace user can approve (`CLAUDE.md`: "Any non-bot user in the workspace can click Approve").
- A failed approval by a bot is only printed to stdout (`print(f"click ignored: ...")`).
- No roles and no account linking.
- No PagerDuty integration (M08).

## Scope

- Table `people` (M04 identity): `org_id`, `id`, `role` (Admin | Member), `slack_user_id`, `slack_confirmed_at`.
- Rule set in `policy.can_approve(approver, request)`: the approver is a person, not a bot; role is Admin or Member (both can run investigations). Bots never pass (ENG-120, ADM-022).
- Failed attempt (GOV-051): a click by someone who fails `can_approve` records `approval_refused` with the reason and the actor, and the request stays `needs_approval`.
- Slack identity (GOV-047, INT-301, SLK-038): on click, look up `slack_user_id` in `people`. If it is not confirmed, reply with a link to approve in the web app (`/approve/{id}`) and do not run. Confirmation is done by the web app sign-in flow (M04).
- PagerDuty (ADM-024): a PagerDuty action always needs a person to approve, even under `always_allow`. Rule added to `policy.check`; the PagerDuty adapter itself is M08.
- Slack card (GitHub sign-in part) is M03-15, not here.

## Acceptance criteria

- [ ] A bot cannot approve a request; the attempt is refused and logged (ADM-022, ENG-120).
- [ ] An approver without a run-investigations role (Admin or Member) is refused; the request stays pending (ENG-201, INT-066, GOV-051).
- [ ] The requester can approve only if the approver rules pass; the requester is not special-cased (INT-066).
- [ ] A refused attempt records `approval_refused` with actor and reason, and the request state does not change (GOV-051).
- [ ] A Slack click from an unconfirmed Slack account does not run the action; the reply contains the web approval link (GOV-047, INT-301, SLK-038).
- [ ] A PagerDuty action requires approval even if its policy is `always_allow` (ADM-024). The test uses a stub PagerDuty action until M08.
- [ ] A confirmed approver's click runs the action exactly once (existing double-click rule kept).

## Tests

- Unit, `tests/test_approver_rules.py` (new): matrix of role, confirmation, bot; PagerDuty rule with a stub action; refused attempt events.
- Unit: `on_click` with a fake Slack client: confirmed person, unconfirmed person (web link reply), bot.
- Locked e2e: `e2e/happy_path.py` approves as a test user. Confirm that the test user is confirmed in the test workspace before enabling the rule, or the locked test will fail (see Notes).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ADM-022 | Traversal service accounts shall not approve actions. | T |
| REQ-ENG-120 | The system shall prevent service accounts from approving action requests. | T |
| REQ-ENG-201 | The system shall allow an approved action only when the approver can run investigations and use the connection the action needs. | T |
| REQ-INT-066 | Only a person who can run investigations and can use the connection the action needs, including the requester, shall approve a Traversal action. | T |
| REQ-GOV-051 | A failed approval attempt by a person who lacks rights shall be recorded as denied and the request shall stay pending. | R |
| REQ-GOV-047 | A Traversal approval from Slack or Teams shall run only after the system confirms the chat account belongs to the approving user; otherwise it shall send a link to approve in the web app. | T |
| REQ-INT-301 | A Traversal approval raised in Slack or Teams shall require the chat account to be confirmed as belonging to the approving user, and an unconfirmed account shall receive a link to approve in the web app. | T |
| REQ-SLK-038 | Traversal shall require the Slack user to be linked to a Traversal account before approving an action in Slack, and shall otherwise send a web approval link. | T |
| REQ-ADM-024 | Traversal PagerDuty actions shall require a person behind them and shall be proposed for approval even under Always allow when a Worker or service account requests them. | T |

## Notes

- GOV-051 says the failed attempt is "recorded as denied". The state of the request does not change; the attempt is recorded as an event with outcome `denied`. Keep the request `needs_approval`.
- Cross-epic: roles are M04 (ENG-201, INT-066 depend on roles). PagerDuty adapter is M08 (Paging adapters).
- Team level excluded (no enterprise features).
- Risk: requiring a confirmed Slack account changes today's behaviour: any workspace member can approve now. Roll out behind a setting, default off, and only turn it on after M04 sign-in exists.
- Risk: the locked e2e test approves as a real Slack user in the test workspace. Before the confirmation rule is turned on, the test user must be linked, or the locked test fails. Do not edit `e2e/`; link the account in the test workspace setup instead.
- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): Should the requester be allowed to approve their own request? INT-066 includes "including the requester" as a condition, not an exclusion. Proposed: allowed if they pass all other rules.
- Soft link: M08-08 (PagerDuty paging adapter); until then the PagerDuty rule is in place but no PagerDuty action can be proposed.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-065 | A Traversal service account shall not approve an action. | T |
| REQ-ENG-121 | The system shall require an action-approval step for a PagerDuty action proposed by a Worker or service account even when its policy is Always allow. | T |
