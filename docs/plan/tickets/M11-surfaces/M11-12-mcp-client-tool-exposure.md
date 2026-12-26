---
id: M11-12
title: MCP client: tool exposure limits, description rules and Blocked list
epic: M11
priority: P1
status: done
size: S
depends_on: [M11-11, M02-01]
reqs: [REQ-INT-168, REQ-INT-169, REQ-INT-170]
---

## Goal
Decide which external MCP tools the agent sees: at most 20 enabled across all servers, a description of 500 characters or fewer, no tool without a description, and a Blocked list that always wins.

## Current state
- Nothing exposed yet (no MCP client). The fixed action table `FIX_ACTIONS` in `connector/app/messages.py` (line 19) is the only tool list, and the M02 tool registry replaces it.

## Scope
- Registry rows for MCP tools: `source='mcp:<server_id>'`, name, description, `enabled`, `blocked` (from the server's Blocked list). These live in the M02 tool registry.
- `exposed_tools(org_id)`: returns enabled tools, minus any name in the Blocked list (Blocked always wins), minus tools with a missing or empty description, minus tools whose description is longer than 500 characters (see Notes).
- Cap: enabling a 21st tool across all servers is rejected with 400 `invalid_argument`. The count is over enabled tools, not registered ones.
- Blocked list is a per-server list of tool names, edited by an admin. Changes apply at the next agent turn (the turn input is built from `exposed_tools`).

## Acceptance criteria
- [ ] The 20th enabled tool is accepted. The 21st, on any server, is rejected with `invalid_argument`.
- [ ] A tool description of 500 characters is exposed. A description of 501 characters is not exposed.
- [ ] A tool with no description (or an empty one) is not in the agent's tool list.
- [ ] A tool that is both enabled and in the Blocked list is not exposed.
- [ ] A Blocked list edit changes the next turn's tool list and not the one in flight.

## Tests
- Unit (`tests/test_mcp_exposure.py`): pure function tests for the cap, length boundary, missing description, blocked-wins, and turn snapshot.
- No e2e change.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-168 | A Traversal MCP Server integration shall allow at most 20 enabled tools across all connected MCP servers. | T |
| REQ-INT-169 | A Traversal MCP tool description shall be 500 characters or fewer and a tool without a description shall not be exposed to the agent. | T |
| REQ-INT-170 | A Traversal MCP Server integration shall exclude every tool named in its Blocked tools list. | T |

## Notes
- Question: A description over 500 characters: reject the tool (this ticket) or truncate to 500? The spec says 'shall be 500 characters or fewer' and does not say what happens to a longer one. **Default (applies unless the owner objects):** reject the tool (fail closed).
- Question: The Blocked list here and the M03 'Blocked' permission state. Should they be one model (recommended) or two? **Default (applies unless the owner objects):** one model.
- Cross-epic: M03 owns per-tool permission values (Blocked, Needs approval, Always allow). This ticket adds the MCP-specific name list.
- Soft link: M03-02 (per-tool permission values, Blocked, Needs approval, Always allow); until then only the Blocked list in this ticket applies.
