---
id: M09-08
title: Generic MCP client and write classification
epic: M09
priority: P1
status: done
size: M
depends_on: [M02-12, M03-01, M02-14]
reqs: [REQ-GOV-008, REQ-GOV-037]
---

## Goal

Add a generic MCP client connector. Every tool it lists is a write tool unless it is confirmed read-only, and an admin can
block tools by name for each MCP integration.

## Current state

- The MCP client is created in M02-14 (transport, auth methods, timeouts, client module). This ticket extends it; it does not build a second client. The MCP server for the agent is M11.
- The gap map (`docs/product/gaps/07-governance-identity-gaps.md`) says "add an MCP adapter in `connector/app/`". The blueprint
  (`docs/product/gap-blueprint.md` section 4) puts connectors in the tool server, not in the Slack connector.

## Scope

- Extends the single shared official Python MCP SDK outbound client in `tools/mcp_client.py` (M02-12 / M02-14, D25) with a connector plugin `mcp` in the M02 tool server. Do not hand-build MCP transport, initialization, or discovery. Keep write classification, secret injection, and evidence recording in Cinipal.
- Classification: each listed tool is `write` by default. A tool is `read` only when both hold: the server sets
  `annotations.readOnlyHint = true`, and an admin has confirmed it in the connection's `read_only_confirmed` list (REQ-GOV-008).
  A write tool goes only through M03's policy and action executor (default blocked). Classification or an admin connection setting cannot enable real writes before the M03-08 demo gate.
- Blocked list (REQ-GOV-037): connection field `blocked_tools` (names). A listed tool is removed from what the agent is offered and
  refused at call time. The field is editable by an admin through the M04 settings page or the M11 API; this ticket adds the field and the enforcement.
- Tool names are compared exactly; no prefix or wildcard matching.

## Acceptance criteria

- [ ] A tool with no annotations is classified `write` (REQ-GOV-008).
- [ ] A tool with `readOnlyHint = true` but not in `read_only_confirmed` is still `write` (REQ-GOV-008).
- [ ] A tool in `blocked_tools` is absent from the offered tool list and refused if called directly (REQ-GOV-037).
- [ ] Blocked-tool names are matched exactly; a near-name is not blocked.
- [ ] Every MCP tool call records its classification in the evidence/audit payload (M06).

## Tests

- Unit (`tests/test_mcp_connector.py`, new file): fake MCP server (in-process) with tools carrying and lacking annotations;
  classification table; blocked-list filtering; exact name matching.
- No network. `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-008 | An MCP tool shall be treated as a write tool unless the system can confirm that it only reads. | R |
| REQ-GOV-037 | The MCP server settings shall let an admin list blocked tools by name for each MCP integration. | T |

## Notes

- Question: "Confirm that it only reads" needs an admin confirmation, not only `readOnlyHint`, which a server can set falsely. This plan requires both. Confirm. **Default (applies unless the owner objects):** both are required: the hint and an admin confirmation.
- Waits on decision D7 ([DECISIONS.md](../../DECISIONS.md)): Where does the adapter live? Blueprint says the tool server (M02); the gap map says `connector/app/`. This plan follows the blueprint.
- Cross-epic: the MCP server surface (`/mcp` for agents to call Cinipal) is M11 and is not in this ticket.
