---
id: M03-02
title: Policy table and effective permission
epic: M03
priority: P0
status: todo
size: M
depends_on: [M03-01]
reqs: [REQ-ADM-009, REQ-GOV-011, REQ-GOV-015, REQ-GOV-003, REQ-GOV-004, REQ-ADM-019, REQ-ENG-199, REQ-INT-062, REQ-WF-079, REQ-DEP-202, REQ-WF-080]
---

## Goal

Store one permission value per tool at org and task level, and compute the effective permission with one pure function: task override, else org default. Tasks are only fully available once M04 supplies task ids, so the org layer ships first.

## Current state

- No permission store. The fixed table in `connector/app/messages.py:19` is the only policy, and it has no values.
- Approval is implicit: every `FIX_ACTIONS` entry needs an Approve click in `connector/app/flow.py` (`on_click`, line 304).
- No tasks or policy hierarchy exist.

## Scope

- Postgres table `tool_policy` (from M01): `org_id`, `tool_id`, `scope` (`org` | `task`), `scope_id` (null for org), `permission` (`blocked` | `needs_approval` | `always_allow`), `set_by`, `set_at`, `reason`. Unique on `(org_id, tool_id, scope, scope_id)`.
- Map the spec terms to the code: "Blocked" = `blocked`, "Needs approval" = `needs_approval` (also called "Ask first" in the spec), "Always allow" = `always_allow`. Use one set of values everywhere.
- Pure function `effective_permission(tool, task_id, org_id)` in `connector/app/policy.py` (new). Order: task, org default, tool default from M03-01. Nothing else.
- Org-level action policy per action name (Blocked, Ask first, Always allow): the same table, with the `FIX_ACTIONS` key as `tool_id`. Each `FIX_ACTIONS` entry gets a policy field.
- Default for each of the six fix actions: `needs_approval` (keeps today's behaviour).
- "Run, ask first, never run" (ENG-199) is the same three values under other names. Document the mapping once in the module docstring.
- The task scope accepts rows now but resolves only when M04 supplies task ids.

## Acceptance criteria

- [ ] `effective_permission` returns the task value when set, else the org value, else the tool default (GOV-015, ADM-009, WF-080). Test each branch.
- [ ] A tool with no row at any level resolves to its M03-01 default, and an unknown tool resolves to `blocked`.
- [ ] Each write tool has one org-level row with one of three values (GOV-003, GOV-011, WF-079).
- [ ] Each action (`FIX_ACTIONS` key) has one org-level policy value of Blocked, Ask first or Always allow, applied across the whole org including Worker investigations (ADM-019, ENG-199, INT-062).
- [ ] GOV-004 wording: each action in the policy table has exactly one of the three values; writing any other value is rejected.
- [ ] A policy change writes `set_by` and `set_at` and does not change rows of other orgs (`org_id`).
- [ ] The Worker rule (DEP-202) is enforced by a `policy.allows(worker_id, action)` check that M03-03 calls. Worker ids can be a stub until M14/M15.
- [ ] Changing a policy takes effect for the next request, and an already-pending request keeps its frozen permission until M03-03 re-checks it.

## Tests

- Unit, `tests/test_policy.py` (new): every branch of `effective_permission`, unknown-tool blocking, value validation, org isolation (rows with another `org_id` are ignored).
- Unit: the six fix actions default to `needs_approval`.
- No network. Database tests use an in-memory SQLite or a fake store until M01 provides Postgres in the test image.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ADM-009 | Resolve shall give each tool a permission of Blocked, Needs approval or Always allow at organization, team or Task level, with the most specific setting winning. | R |
| REQ-GOV-011 | The system shall store an organization-wide default permission for each integration tool. | R |
| REQ-GOV-015 | The effective permission for a tool shall be the Task override if set, else the team override if set, else the organization default. | R |
| REQ-GOV-003 | Each write tool shall have one of three permission values: Blocked, Needs approval, Always allow. | R |
| REQ-GOV-004 | Each action in Traversal shall have one of three policy values: Blocked, Ask first, Always allow. | T |
| REQ-ADM-019 | Traversal Actions policy shall be one of Blocked, Ask first or Always allow for each action across the whole organization. | T |
| REQ-ENG-199 | The system shall set each action to one of run, ask first or never run, for the whole organization. | T |
| REQ-INT-062 | Traversal action policy shall be one of Blocked, Ask first or Always allow, and shall apply to the whole organization including Worker investigations. | T |
| REQ-WF-079 | Each write action has one organization-level policy of Blocked, Needs approval (Ask first), or Always allow. | R,T |
| REQ-DEP-202 | Traversal policies shall define which actions each Worker may take in which systems, and the platform shall enforce them. | T |
| REQ-WF-080 | A team-level or task-level policy overrides the organization policy, and the most specific setting applies (task, team, organization, tool default). | R |

## Notes

- REQ-WF-080 and REQ-ADM-009 need task ids from M04. Only the org layer is required for the first release. Task rows are stored so that no migration is needed later.
- Team level excluded (no enterprise features).
- REQ-DEP-202 (Worker policies) is listed as P0 but Workers are M15. This ticket adds the table columns and the check hook; the Worker enforcement is verified with a stub until M15.
- Cross-epic: REQ-INT-062 and REQ-DEP-202 mention Workers; the owner of Worker ids is M15.
- Question: Should the org-level value for a tool and the action policy for the same tool be one row, or two? This ticket assumes one row, because each fix action is one tool. **Default (applies unless the owner objects):** one row (each fix action is one tool).
