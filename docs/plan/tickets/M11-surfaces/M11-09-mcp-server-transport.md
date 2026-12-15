---
id: M11-09
title: MCP server: stateless Streamable HTTP at /mcp/v2 with the tool registry
epic: M11
priority: P1
status: todo
size: M
depends_on: [M11-02, M11-03]
reqs: [REQ-MCP-001, REQ-MCP-003, REQ-INT-173, REQ-WF-146, REQ-WF-151]
---

## Goal
Serve Cinipal as an MCP server at `/mcp/v2`, stateless Streamable HTTP, reachable only with an MCP key, with one tool registry shared with the REST API.

## Current state
- No MCP server in `connector/` or `agent/` (grep finds none).
- Nearest surfaces: `GET :8070/events` and the Slack ask turn. The agent's tools are Bash, Read, Grep and Glob (`agent/bin/cinipal-agent`, `--tools`).
- The telemetry helpers `cinipal-logs` and `cinipal-metrics` run only inside the agent container (`agent/bin`).

## Scope
- Mount an MCP server (Streamable HTTP, stateless) at `/mcp/v2` in the `api/` service. Pin the MCP SDK version in `api/requirements.txt`. Public URL: `{CINIPAL_PUBLIC_URL}/mcp/v2`.
- Auth: a Bearer `kind=mcp` key from M11-02. Any other key or no key gets 401 `unauthenticated` with `WWW-Authenticate: Bearer`.
- Stateless: no `Mcp-Session-Id`, each request is self-contained. `GET /mcp/v2` returns 405 (no server-initiated stream).
- Tool registry in `api/mcp/tools.py`: name, description (500 characters or fewer), JSON schema, handler. Handlers call the same service functions as the REST routes (M11-03, M11-04). No second copy of the logic.
- Read-only telemetry tool `query_telemetry` (WF-151) runs through the M02 tool layer, read path only, with policy check and evidence recording. No write tool is registered here.
- Tool set: see QUESTION Q1. The registry exposes exactly the approved names.

## Acceptance criteria
- [ ] An MCP initialize request with a valid MCP key returns the server name and version. Two sequential tool calls on separate requests both succeed without any session header.
- [ ] `GET /mcp/v2` returns 405.
- [ ] A missing key, an `invalid` key and a personal key on `/mcp/v2` each return 401 with `WWW-Authenticate: Bearer`. A personal key on `/mcp/v2` is refused (surface rule in M11-02 applies to REST keys only; decide per Q2).
- [ ] `tools/list` returns exactly the names approved under Q1. Every description is at most 500 characters (test asserts this).
- [ ] `query_telemetry` appears in the tool list and no tool with a write effect is listed.
- [ ] The MCP route and the REST route for the same investigation return the same record (one service, two adapters).

## Tests
- Unit (`tests/test_mcp_transport.py`, in-process MCP client or raw JSON-RPC through TestClient): auth, statelessness, GET 405, tool list, description length, read-only check on `query_telemetry`.
- Live check (optional, unlocked): `scripts/mcp_check.py` with a real MCP client against the running stack.
- No e2e change.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-MCP-001 | Resolve shall serve MCP at `https://agent.resolve.ai/mcp/v2` as stateless Streamable HTTP. | R |
| REQ-MCP-003 | Resolve MCP shall expose the 11 tools `ask`, `start_investigation`, `steer_investigation`, `get_investigation`, `list_investigations`, `get_chat`, `list_chats`, `list_alerts`, `read_file`, `upload_attachment`, `submit_feedback`. | R |
| REQ-INT-173 | The Resolve MCP server shall run as stateless Streamable HTTP at `/mcp/v2` and shall expose the eleven tools named in A.2.1. | R |
| REQ-WF-146 | The Traversal MCP server exposes investigate, read_investigation, read_citation, list_investigations, product_feedback, list_knowledge, read_knowledge, list_workers, read_worker, read_worker_feed, and send_to_worker. | T |
| REQ-WF-151 | Resolve MCP and API expose investigation creation, telemetry queries, and investigation retrieval to any MCP-compatible client. | R |

## Notes
- QUESTION Q1: Which tools. Three sets are in the inputs and they differ. (a) The epic's six: `ask`, `investigate`, `get_investigation`, `read_citation`, `steer`, `submit_feedback`. (b) REQ-MCP-003 (Resolve): `ask`, `start_investigation`, `steer_investigation`, `get_investigation`, `list_investigations`, `get_chat`, `list_chats`, `list_alerts`, `read_file`, `upload_attachment`, `submit_feedback`. (c) REQ-WF-146 (Traversal): `investigate`, `read_investigation`, `read_citation`, `list_investigations`, `product_feedback`, `list_knowledge`, `read_knowledge`, `list_workers`, `read_worker`, `read_worker_feed`, `send_to_worker`. The requirements say '11 tools' and the epic says six. Decide which names are public before this ticket is built.
- QUESTION Q2: Can a personal key call `/mcp/v2`? The spec (API-005/MCP-002) allows personal keys on MCP. M11-02 makes `mcp` kind keys MCP-only. Confirm which key kinds MCP accepts.
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): The MCP URL path. The spec says `/mcp/v2`. This ticket serves `/mcp/v2` and the trailing-slash variant as a redirect.
- Cross-epic: `query_telemetry` needs the M02 tool layer and at least one M09 connector (Grafana, Prometheus or Loki) to return data. Without M09 it returns the existing Loki and Prometheus helpers only.
- Soft link: M02-05 (tool layer read path that query_telemetry runs through); until then query_telemetry is not registered and the other tools ship.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-MCP-009 | Traversal MCP shall be served at `https://api.traversal.com/mcp` over streamable HTTP, and single-tenant or BYOC deployments shall use the organization API URL with `/mcp/`. | T |
