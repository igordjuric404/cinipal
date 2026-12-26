---
id: M01-03
title: Per-call retry and timeout for model and tool calls
epic: M01
priority: P0
status: done
size: S
depends_on: [M01-02]
reqs: [REQ-ENG-129]
---

## Goal

Give each model call and each tool call its own timeout and retry policy, so that one slow Loki query or one rate-limited model call is retried alone instead of restarting the whole turn.

## Current state

- `connector/app/agent.py`: `TIMEOUT = int(os.environ.get("AGENT_TURN_TIMEOUT", "300"))`. One timer kills the whole turn container (`run_turn`, `kill()`).
- `connector/app/flow.py`: `RETRY_DELAYS = (10, 30)` and `RETRYABLE_RE` (429, 529, rate limit, overloaded). Retry is per turn in `_run_queued`, and it starts a new container and session.
- `agent/bin/cinipal-logs` and `agent/bin/cinipal-metrics` call Loki and Prometheus with `curl --max-time 20`, and no retry.
- Tool calls are not separate units: the agent calls the CLI wrappers from inside one turn.

## Scope

- Policy module `connector/app/calls.py`: `CallPolicy(timeout_s, max_retries, backoff_s, retry_on)` with named policies `model_turn`, `tool_read`, `tool_write` (write tools are never retried automatically: `max_retries=0`). Values come from config keys `CALL_TIMEOUT_MODEL_S`, `CALL_TIMEOUT_TOOL_S`, `CALL_RETRIES_TOOL` (defaults keep today's 300 s turn timeout and the `(10, 30)` retry delays).
- Connector side: wrap `run_turn` with the `model_turn` policy and record each attempt as a `step_runs` row (M01-02). Replace `RETRY_DELAYS` with the policy.
- Agent side: `agent/bin/cinipal-logs` and `cinipal-metrics` get a retry loop for HTTP 429, 5xx and connection errors, using the `tool_read` policy, and they log each attempt to stderr with the call's own timeout. The M02 tool server will reuse `calls.py` for MCP tool calls; this ticket does not build the server.
- Every retried call event records `{call_kind, attempt, timeout_s, error (redacted)}`.

## Acceptance criteria

- [ ] A model turn that fails with HTTP 429 is retried with the delays from the policy (`10, 30`), each attempt is a separate `step_runs` row, and the total is at most `max_retries + 1`.
- [ ] A tool read that times out is retried once with its own timeout; the turn is not restarted.
- [ ] A write tool call is never retried automatically (unit test on `tool_write`).
- [ ] Each attempt emits an event with its `call_kind`, `attempt` and `timeout_s`; error text passes through `redact()`.
- [ ] With no config keys set, behaviour matches today's: 300 s turn timeout and `(10, 30)` delays.

## Tests

- Unit tests in `tests/`: policy selection, backoff sequence, write-tool no-retry, redaction of error text. Use a fake clock and a fake call.
- Shell tests for the `cinipal-logs` / `cinipal-metrics` retry path with a stub HTTP server (run in the existing e2e image through a new unlocked script `scripts/call_retry_check.sh`).
- Locked e2e stays unchanged.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-129 | The system shall run each model call and each tool call as a separately retryable unit with its own timeout. | T |

## Notes

- Cross-epic: M02 (tool server applies the same `CallPolicy` to every MCP tool call; MCP tool calls are the real "tool call" unit after M02), M09 (per-connector timeouts).
- Question: Should a model call retry after a timeout as well as after rate-limit errors? Today only rate limits retry. **Default (applies unless the owner objects):** yes, once with backoff, for model calls only. Tool writes are never retried.
