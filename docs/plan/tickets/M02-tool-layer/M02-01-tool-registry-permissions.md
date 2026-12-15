---
id: M02-01
title: Tool registry and permission model
epic: M02
priority: P0
status: todo
size: M
depends_on: [M01-01]
reqs: [REQ-INT-041, REQ-INT-042, REQ-INT-046, REQ-INT-047]
---

## Goal

Create the tool registry: every tool of every connection has one read or write classification and exactly one permission (Blocked, Needs approval, Always allow). A new write tool starts at Needs approval, and a Blocked tool can never be proposed.

## Current state

- No tool registry or permission field exists.
- `connector/app/messages.py` `FIX_ACTIONS` (top of file) is the only write list: six entries, each mapped to a path and one parameter. It has no classification or permission.
- Read tools are fixed by deny rules in `agent/bin/cinipal-agent` (`--permission-mode dontAsk` plus deny rules), not by data.
- `connector/app/flow.py` `on_click()` and `execute()` run the fix calls with no permission check.

## Scope

- New Postgres table `tools` (every row has `org_id`): `id`, `org_id`, `connection_id` (FK, added in M02-03), `name`, `kind` (`read` | `write`), `permission` (`blocked` | `needs_approval` | `always_allow`), `classified_by` (`plugin` | `admin` | `mcp_hint` | `default`), `classified_at`, `input_schema_sha256`, `unique (org_id, connection_id, name)`.
- Python module `tools/registry.py` (new package `tools/` in the repo root, next to `connector/`): `register(tool)`, `classify(tool, kind)`, `permission_for(tool_id)`.
- Rules in code: a read tool registered for the first time gets `always_allow`; a write tool gets `needs_approval`; a tool with no classification is treated as a write (default `needs_approval`, never `always_allow`).
- Permission value `blocked` is a hard stop: `request_action()` refuses before any proposal row is written.
- The six existing fix actions are registered as write tools of the demo connection (`orders-sync`, `payment-webhook`), so `FIX_ACTIONS` becomes a view of the registry. Keep the same action names: the prompt, schema and locked tests depend on them.
- Permission enum and kind enum as one Python `Enum` each, with a DB `CHECK` constraint.

## Acceptance criteria

- [ ] Registering a read tool sets `permission = always_allow`; registering a write tool sets `permission = needs_approval`, unless an admin already set another value for the same tool name.
- [ ] A tool with no `kind` is stored as a write and gets `needs_approval`.
- [ ] `request_action()` on a tool with `permission = blocked` raises and writes no proposal row (test with a DB fixture).
- [ ] Each permission value is one of the three values; any other value is rejected by the DB check and by the Python enum.
- [ ] The six fix actions in `FIX_ACTIONS` are all registered as write tools with `needs_approval`; the action names are unchanged.
- [ ] Every row has a non-null `org_id`.

## Tests

- Unit, `tests/test_tool_registry.py` (new, no network, no DB: use the in-memory registry class): classification defaults, unknown kind, enum values, blocked refusal.
- Unit, `tests/test_consistency.py` (existing): extend it to check that the registered fix action names equal the `FIX_ACTIONS` keys.
- DB test (once M01 Postgres exists): migration creates the table and the check constraints.
- Live: `make e2e-demo` still passes (locked; do not edit).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-041 | Each Resolve integration tool shall be classified as read or write, and read tools shall start as Always allow. | R |
| REQ-INT-042 | Each Resolve tool shall have one permission from Blocked, Needs approval or Always allow. | R |
| REQ-INT-046 | A newly classified write tool shall start at Needs approval. | R |
| REQ-INT-047 | Resolve shall never request an action on a tool whose permission is Blocked. | R |

## Notes

- Permission resolution by task and org is M02-08. This ticket only stores the org-level value.
- The approval flow (expiry, frozen args, statuses) is M03. This ticket provides the permission check that M03 calls.
- The MCP classification rule (write unless it can confirm read only) is M02-13.
- Cross-epic: M01 provides the Postgres connection and migrations. M03 consumes `permission_for`.
