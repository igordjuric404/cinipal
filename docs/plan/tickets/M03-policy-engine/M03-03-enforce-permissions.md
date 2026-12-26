---
id: M03-03
title: Enforce permissions in code before request, approval and run
epic: M03
priority: P0
status: done
size: M
depends_on: [M03-01, M03-02, M02-03, M04-02, M04-06]
reqs: [REQ-GOV-005, REQ-WF-068, REQ-GOV-278, REQ-ADM-015, REQ-DEP-182, REQ-DEP-183, REQ-DEP-203, REQ-ENG-089, REQ-GOV-043, REQ-GOV-044, REQ-GOV-257, REQ-WF-085]
---

## Goal

Put one permission check in code at each of the three points where an action can move: when the agent requests it, when a person approves it, and immediately before it runs. A Blocked tool is never requested, and an approved action runs exactly as filed.

## Current state

- `connector/app/flow.py` `run_incident` (around line 188) files the proposal after the investigate turn. It checks only `plan["runnable"]`, which means "in `FIX_ACTIONS`" (`messages.fix_plan`, line 150).
- `on_click` (line 304) checks proposal state, that `users.info` works, and that the user is not a bot (line 323). It has no permission check.
- `execute` (line 360) reads `plan["path"]` and `plan["params"]` from the stored proposal and posts to `/admin/fix/<path>` with `X-Approved-By` and `X-Proposal-Id`. Its docstring says the path comes from the fixed table, which holds today. No permission check runs before the call.
- Prompt-level restriction only: `agent/prompt-investigate.md` lists the actions. Code must enforce what the prompt suggests.

## Scope

- New module `connector/app/policy.py` with `check(stage, tool, org_id, task_id, actor)` where `stage` is `request` | `approve` | `run`. This is the only write decision authority. It returns `allow`, `needs_approval`, or `deny` with a reason, using M03-02's `effective_permission`, current M04 identity and roles, and current M02 connection and credential state. No cached approval or connection switch can override denial.
- `request` stage (in `run_incident`, before `fix_proposed`): `blocked` means no proposal row, no `fix_proposed` event, no buttons, and the action is not in the agent's view (GOV-005). `needs_approval` creates the request (M03-05). `always_allow` is allowed only when the policy row says so and the tool kind is write (M03-11 handles the admin path).
- `approve` stage (in `on_click`, after the bot check): re-run `check`. If the result is `blocked` or the approver lacks rights, record `fix_denied` or `approval_refused` and keep the request pending (GOV-051 in M03-11).
- `run` stage (top of `execute`, before the HTTP call): re-run `check` from the stored permission and the current policy. A `blocked` result stops the run and records `action_blocked`.
- Agent side: `agent/prompt-investigate.md` and `agent/schema-investigate.json` may still mention blocked actions, but the registry is the source of truth. Do not add a kind id to `connector/` or `agent/prompt-*.md` (see `tests/test_consistency.py`).
- Every check result is logged as an event with `org_id`, tool, stage and reason.
- The M02 tool server stays read-only. Proposal, approval and dispatch entry points call this same M03 policy function for writes.

## Acceptance criteria

- [ ] A tool with effective permission `blocked` produces no proposal, no event other than one `policy_blocked` log line, and no button (GOV-005, DEP-182).
- [ ] A write-type mitigation waits for approval; only tools whose effective permission is enabled can be proposed (WF-068).
- [ ] An action whose action policy is `blocked` is never run (GOV-278). Test with the policy set to `blocked` for `rebuild_price_cache`.
- [ ] `check` runs at request, approval and run. Tests show each stage can deny an action that the earlier stage allowed (ADM-015, DEP-183, GOV-043, GOV-044).
- [ ] Permission is changed between request and approval: the approval is refused and the request stays pending with reason recorded.
- [ ] Permission is changed between approval and run: `execute` does not call `/admin/fix`, and records `action_blocked`.
- [ ] Human approval is required for every action whose policy is `needs_approval` (DEP-203); no code path runs it without an approval event.
- [ ] A recommendation is labelled as a suggestion, and runs only when the connection has write access and the policy allows it (ENG-089; the connection check is in M03-04).
- [ ] The permission check lives in code, not in a prompt. A unit test proves that a prompt saying "run it" cannot bypass `check` (GOV-257).
- [ ] Execution runs the stored plan exactly: the path, parameters and target that were filed are the ones sent. A test asserts the HTTP request equals the stored plan (WF-085).
- [ ] The permission is re-checked at approval and again just before run (WF-085).

## Tests

- Unit, `tests/test_policy_enforcement.py` (new): `check` at each stage with each permission value; a fake `FIX_ACTIONS` client that records calls, asserting zero calls for a blocked tool.
- Unit: `on_click` and `execute` with a fake Slack client and a fake orders-sync (`urllib` patched), covering the change-between-stages cases.
- Existing `tests/test_judge_and_agent.py` must keep passing.
- Live: the locked `e2e/happy_path.py` and `e2e/strict_check.py` must pass unchanged (`make e2e-strict`). These run with `make up` and a real Slack workspace (test workspace only).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-005 | A Blocked tool shall not be requested, shall not appear to the agent, and shall produce no action events. | R |
| REQ-WF-068 | A write-type mitigation proposed in an incident waits for approval; incident write actions use only write tools that are enabled. | R |
| REQ-GOV-278 | Traversal shall run a remediation action only when the action policy is Ask first or Always allow, and shall not run a Blocked action. | T |
| REQ-ADM-015 | Resolve shall check tool permission at request, at approval and again before the action runs. | R |
| REQ-DEP-182 | Resolve shall classify each action as Blocked, Needs approval or Always allow, and shall never request a Blocked tool. | R |
| REQ-DEP-183 | Resolve shall re-check tool permission when an action is approved and again before it runs. | R |
| REQ-DEP-203 | Traversal shall require human approval for actions where teams configure it. | T |
| REQ-ENG-089 | The system shall label recommendations as suggestions and run no action unless the connection has write access and the action policy allows it. | T |
| REQ-GOV-043 | On approval, the system shall re-check the tool permission. | R |
| REQ-GOV-044 | Immediately before running an approved action, the system shall re-check the tool permission. | R |
| REQ-GOV-257 | Resolve shall enforce tool permissions in code before every execution, not through prompt instructions. | R |
| REQ-WF-085 | An approved action runs exactly as proposed, and permission is re-checked at approval and again just before execution. | R,T |

## Notes

- This is the core of the epic. It depends on M03-02 for values and on M03-05 for the request row. If M01 is not ready, the request row can be an in-memory store behind the same interface, but it must not be shipped that way.
- Risk: `on_click` has an early return for a non-pending proposal (line 311-313). The new checks go after the bot check so that a blocked action does not reach `update_quiet` as "Approved".
- Question: When a permission is changed to `blocked` while a request is pending, should the buttons be removed right away, or only when someone clicks? Proposed: remove on the next update of the card, and refuse the click. **Default (applies unless the owner objects):** remove on the next card update and refuse the click.
- Cross-epic: ENG-089 mentions write access; the connection model is in M03-04.
- Team level excluded (no enterprise features).
