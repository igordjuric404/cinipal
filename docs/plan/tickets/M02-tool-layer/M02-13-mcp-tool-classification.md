---
id: M02-13
title: MCP tool classification and approval default
epic: M02
priority: P1
status: todo
size: S
depends_on: [M02-01, M02-12]
reqs: [REQ-MCP-023, REQ-MCP-024, REQ-INT-045]
---

## Goal

Classify every MCP tool as read or write from its hints and its schema. Treat a tool as a write unless it can confirm it only reads. A newly seen MCP write tool starts at Needs approval.

## Current state

- No MCP client exists (M02-12 adds it). The approval gate covers only the six fix calls (`connector/app/flow.py` `on_click()`).
- Read limits for the agent are deny rules in `agent/bin/cinipal-agent`, not tool classification.

## Scope

- Classification function `tools/classify.py`: `classify_mcp(tool) -> (kind, reason)`. A tool is `read` only when `annotations.readOnlyHint` is true AND `annotations.destructiveHint` is not true AND no name or description token matches a write verb list (`create`, `update`, `delete`, `write`, `post`, `put`, `patch`, `restart`, `scale`, `set`, `send`, `merge`, `close`, `apply`, `exec`). Any missing or conflicting hint → `write`. Name and description are used only to downgrade to `write`, never to upgrade.
- On first sight (new tool name for a connection) the tool is registered with `kind` from the classifier and `permission = needs_approval` when `kind = write` (REQ-MCP-024; same default as REQ-INT-046 in M02-01). A `read` tool starts at `always_allow`.
- A later change to a tool's `inputSchema` (hash changes) resets its permission to `needs_approval` until an admin sets it again. Record `classified_by = mcp_hint`.
- Admin can override the classification (`classified_by = admin`), but an override cannot make a tool `read` if the hints say `destructiveHint = true`.

## Acceptance criteria

- [ ] A tool with `readOnlyHint: true` and no destructive hint and no write verb is `read` (test).
- [ ] A tool with no annotations is `write` (test).
- [ ] A tool with `readOnlyHint: true` and a name containing `delete` is `write` (test).
- [ ] A new write tool is stored with `permission = needs_approval` (test through M02-12's stub server).
- [ ] A changed input schema resets the permission to `needs_approval` (test).
- [ ] An admin cannot classify a `destructiveHint: true` tool as read (test).

## Tests

- Unit, `tests/test_mcp_classify.py` (new, pure functions): table of hint combinations, verbs, reset on schema change, override rule.
- Unit with M02-12's stub MCP server: first sight registration.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-MCP-023 | Resolve as an MCP client shall classify each tool read or write from readOnlyHint, destructiveHint, name, description and inputs, and shall treat a tool as write when unsure. | R |
| REQ-MCP-024 | Resolve shall set a newly seen MCP write tool to Needs approval. | R |
| REQ-INT-045 | Resolve shall treat an MCP tool as a write tool unless it can confirm the tool only reads. | R |

## Notes

- REQ-INT-045 and REQ-MCP-023 state the same default from two spec files. Both are implemented by the one classifier here.
- Question: Should the name and description heuristics be used at all? Proposal: yes, as a downgrade only (write when a write verb is present). The spec allows it but does not require it. **Default (applies unless the owner objects):** yes, as a downgrade only (a write verb means write; never lowers a write).
- Cross-epic: M03 consumes `needs_approval` in the approval lifecycle; M16 autonomy per category builds on `kind`.
