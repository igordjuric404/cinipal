---
id: M02-05
title: Tool server boundary and evidence ledger
epic: M02
priority: P0
status: todo
size: M
depends_on: [M01-01, M02-01, M02-04, M06-02, M17-07]
reqs: [REQ-INT-006]
---

## Goal

Put one MCP tool server between the agent and every connector. The agent container holds only the model token and calls the tool server; every read goes through the server, which checks policy, applies limits, and records evidence (query text, time range, result hash). Credentials never reach the agent or the model.

## Current state

- The agent reads data through two bash helpers: `agent/bin/cinipal-logs` (Loki `query_range`, `--since`, `--limit` up to 1000, 20 s curl timeout) and `agent/bin/cinipal-metrics` (Prometheus). Both are allowed by deny rules in `agent/bin/cinipal-agent`.
- The agent container receives `CLAUDE_CODE_OAUTH_TOKEN` through `connector/app/agent.py` (env). That is the only secret it should hold after this ticket (REQ-INT-006).
- `connector/app/agent.py` passes `LOKI_URL`, `PROM_URL` and `GRAFANA_URL` into every agent container (`-e` flags, line 36), so the agent can reach the data sources directly today.
- No evidence record exists. The event log in `connector/app/eventlog.py` records events, not queries with result hashes.

## Scope

- New service `tools/` (container `cinipal-tools`, port internal only, in `connector/compose.yml` or a new compose file) exposing an MCP server over Streamable HTTP built on the **official Python MCP SDK (`mcp`)** (D25, matching M11-09 — do not hand-build MCP framing or Streamable HTTP transport) with tools `read` (typed: `connection`, `tool`, `arguments`) and `list_tools`. It is the only path to connector reads.
- Each call is handled in this order: (1) look up the tool and its permission (M02-01), refuse `blocked`; (2) validate arguments against the tool's JSON schema; (3) apply limits (M02-07, timeouts from M02-14); (4) inject read secrets (M02-04); (5) call the connector; (6) redact the result (see M02-07); (7) write the evidence row; (8) return the result to the agent.
- Use the M01 investigation ID, resolved from the thread or alert mapping, for ownership, evidence, cancellation and resume. Bind the per-turn token to the org and investigation and reject a mismatched ID rather than falling back to the Slack channel.
- Evidence table `evidence`: `id`, `org_id`, `investigation_id`, `connection_id`, `tool`, `query_text`, `range_start`, `range_end`, `result_sha256`, redacted result, `row_count`, `created_at`. Store the redacted result before returning it; M07-03 matches excerpts against it. Apply M17-07's allowlist before outbound HTTP.
- Agent side: the agent container gets `CINIPAL_TOOLS_URL` and a per-turn token for the tool server. The `cinipal-logs` and `cinipal-metrics` helpers become thin clients of the tool server (same arguments, same output format), so the agent prompts and the replay fixtures keep working.
- Remove the Loki and Prometheus URLs from the agent container environment (they remain in the `tools` container).
- Deny rules in `agent/bin/cinipal-agent` are kept.

## Acceptance criteria

- [ ] The agent container's environment contains the model token and `CINIPAL_TOOLS_URL`, and no other secret (test: `docker compose config` for the agent service, plus `env` inside a test run).
- [ ] A read through `cinipal-logs` returns the same line format as before (test on a recorded Loki response).
- [ ] Every successful read writes one `evidence` row with a SHA-256 of the result bytes (test: hash equals the hash of the returned text).
- [ ] Two simultaneous threads in one channel have separate owners, evidence and sessions; cancel and resume affect only the addressed investigation, and a token from the other investigation is refused.
- [ ] A read with a `blocked` tool is refused and writes no evidence row.
- [ ] A read whose arguments fail the schema is refused with no connector call.
- [ ] No integration credential string appears in an agent input, an agent output or an evidence row (test with a marker secret).
- [ ] An outbound call to a host not in the connection's `destinations` is refused (M02-03).

## Tests

- Unit, `tests/test_tool_server.py` (new, fake connector, no network): order of checks, evidence hash, refusal paths.
- Unit, `tests/test_agent_env.py` (new): the agent service has no Loki, Prometheus or integration secrets in its env.
- Live (new, unlocked): `scripts/tool_server_check.py` run through `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/tool_server_check.py` against the running stack: one read, one evidence row, hash match.
- Locked `make e2e-agent` and `make e2e` (replay) must still pass; if the helper output format changes they fail and the change is rejected (see Risks).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-006 | Integration credentials shall never be passed to the agent or to a model; the agent shall receive only tool results. | R |

## Notes

- Evidence ledger (query, range, result hash) is listed in the epic's delivers but has no requirement id in the input. It is built here because the tool server is the only place that sees the query. M07 uses the rows for citations.
- The investigation ID and thread and alert mappings are established in M01-01, not deferred to M07.
- Risks: the locked e2e suite and the replay fixtures (`agent/fixtures/replay-*.jsonl`, locked for investigate and verify) replay the bash helper calls. Keep the helper names and output format. Changing `agent/prompt-*.md` needs `make build`.
- Size is M, but split off the evidence ledger into a separate ticket if this runs past 5 days.
- Cross-epic: M09 writes the Loki, Prometheus and Grafana connectors behind this server. M17 moves the server into the customer-side gateway.
