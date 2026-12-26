---
id: M03-01
title: Tool registry and read/write classification
epic: M03
priority: P0
status: done
size: M
depends_on: [M02-01]
reqs: [REQ-ADM-010, REQ-GOV-001, REQ-WF-082, REQ-WF-083, REQ-VIS-183]
---

## Goal

Give every integration tool one registry entry with a read or write classification, a default permission, and an owner connection. A tool that is not in the registry is treated as blocked, and an MCP tool is treated as write unless it is confirmed read-only.

## Current state

- No tool registry. Writes exist only as `FIX_ACTIONS` in `connector/app/messages.py:19` (six entries: `rebuild_price_cache`, `lower_sync_rate`, `restart_worker_pool`, `disable_flag`, `restart_consumer`, `reload_signing_key`).
- Reads are a CLI allowlist in `agent/bin/cinipal-agent:144` (`Bash(cinipal-logs *)`, `Bash(cinipal-metrics *)`, `Read(//kb/**)`) with a deny list at `:128`.
- An action not in `FIX_ACTIONS` gets no buttons (`messages.fix_plan`, `connector/app/messages.py:150`). That is the only "unknown" handling today, and it is not a policy default.
- No MCP client exists.

## Scope

- Add `connector/app/tools.py` (or the M02 tool-layer package once it exists) with a `ToolSpec` record: `name`, `connection_id`, `kind` (`read` | `write`), `default_permission`, `mcp_confirmed_read_only` (bool), `params_schema`.
- Seed the registry from `FIX_ACTIONS`: the six write tools get `kind=write`, `default_permission=needs_approval`. The agent's read commands (`cinipal-logs`, `cinipal-metrics`, KB read) get `kind=read`, `default_permission=always_allow`.
- Classification rule: `kind` is `write` unless the spec says read. MCP tools default to `write` unless `mcp_confirmed_read_only` is true.
- Unknown tool name: resolves to blocked, never to a default write permission.
- Postgres table `tools` (from M01): `org_id`, `tool_id`, `connection_id`, `kind`, `default_permission`, `created_at`. Every row carries `org_id`.
- Admin-visible list of write actions with their default permission and approval requirement, served by a function the web app (M04) and Slack can call.
- Built-in read tools default to Always allow (ADM-010). New write tools default to Needs approval (ADM-010, WF-082).

## Acceptance criteria

- [ ] Every entry of `FIX_ACTIONS` maps to a registry entry with `kind=write` and `default_permission=needs_approval`.
- [ ] Built-in read tools have `kind=read` and `default_permission=always_allow`.
- [ ] A newly registered write tool starts at `needs_approval`, not `always_allow`, without any code path that sets it otherwise.
- [ ] A tool name not in the registry resolves to `blocked` (WF-082).
- [ ] An MCP tool with `mcp_confirmed_read_only` unset or false is classified `write` (WF-083).
- [ ] The function that lists write actions returns, for each, the default permission and whether approval is required (VIS-183).
- [ ] Every registry row carries `org_id` (Design rule 4).
- [ ] The existing `tests/test_consistency.py` still passes, so the fix lists in demo, connector, schema, prompt and oracle still agree.

## Tests

- Unit, in `tests/test_tool_registry.py` (new, unlocked): classification of each `FIX_ACTIONS` entry, unknown-name blocking, MCP default, default permissions, list output.
- Unit: `tests/test_consistency.py` (existing) extended to check that the registry's write set equals the `FIX_ACTIONS` keys.
- No network, no Slack, no model.
- No change to `e2e/`, `agent/fixtures/` or `deploy/sim/` (locked).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ADM-010 | Resolve built-in read tools shall default to Always allow, and new write tools shall default to Needs approval. | R |
| REQ-GOV-001 | The system shall classify every integration tool as either a read tool or a write tool. | R,T |
| REQ-WF-082 | A new Resolve tool starts at Needs approval; a tool the system does not recognise is blocked. | R |
| REQ-WF-083 | An MCP tool is treated as a write tool unless the system can confirm it only reads. | R |
| REQ-VIS-183 | A list of write actions, with each action's default policy and approval requirement, shall accompany any claim of read-only operation. | R,T |

## Notes

- Cross-epic: the MCP client (WF-083) and the generic MCP connector belong to M09. This ticket only defines the classification rule; M09 supplies the MCP tool list.
- Cross-epic: VIS-183 is a documentation claim as much as an API. Its read-only statement belongs in the public trust page, which is not in this repo yet.
- Depends on the M02 connector interface (`tools()` with typed read and write params). If M02 is not ready, a temporary registry in code is acceptable, but it must move to the table before M03-02.
