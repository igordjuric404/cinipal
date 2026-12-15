---
id: M11-10
title: MCP investigation tools: investigate, wait, follow-up, read and ui_url
epic: M11
priority: P1
status: todo
size: M
depends_on: [M11-03, M11-04, M11-09]
reqs: [REQ-MCP-005, REQ-MCP-014, REQ-MCP-015, REQ-MCP-016, REQ-MCP-017, REQ-ENG-025, REQ-ENG-026, REQ-ENG-198]
---

## Goal
Let an MCP client start an investigation and get the report back within a wait limit, continue it with `follow_up_session_id`, read its status and report while it runs, and get a web-app link in every response.

## Current state
- No MCP investigation tools. Investigations start only from Slack `channel_created` (`flow.py` `run_incident`). The turn has no caller-facing entry point.
- Session resume is per channel (`flow.py` `self.sessions`). No caller check exists.
- There is one agent model (`AGENT_MODEL`, default sonnet, `agent/bin/cinipal-agent`). No lightning depth.
- The only link is a Grafana dashboard link (`connector/app/messages.py`). There is no web app for `ui_url`.

## Scope
- `investigate` tool (name per Q1): params `source` (string) or `alertId`, `mode` (`lightning` when omitted, `default` for the full run), `wait_seconds` (integer, 0 to the cap in Q3), `follow_up_session_id` (optional), `labels` (optional). Calls the M11-03 service with the mode; waits up to `wait_seconds` for completion. Returns the report when complete, else `{session_id, status: running}`.
- `start_investigation` semantics (MCP-005): every call creates a new investigation. No dedupe on the source text. Each record gets `billable=true` so M12 can meter it.
- `follow_up_session_id`: continues the caller's own session through the M11-04 sessions path. Another caller's session gets an error result (`permission_denied`).
- `get_investigation` tool (`read_investigation` in WF-146): takes a session id or investigation id, waits up to `wait_seconds` for the report while the run is active (MCP-016), and returns status and the latest report version.
- Status and report by session id (ENG-198): the same get call returns `status`, `isComplete` and report content for a running investigation.
- `ui_url` (MCP-017): every response includes `{CINIPAL_PUBLIC_URL}/investigations/{id}`.
- Mode mapping (ENG-025): `lightning` maps to a config value `AGENT_MODEL_LIGHTNING`; if that is unset, both modes use `AGENT_MODEL`. Real depth modes are M13.

## Acceptance criteria
- [ ] `investigate` with no `mode` records depth `lightning`. With `mode=default` it records `default`. Test asserts the run record.
- [ ] With `wait_seconds=N`, a run that completes within N returns the report. A run that does not complete returns `session_id` and `status: running` (two tests, fake clock).
- [ ] Two identical `investigate` calls create two investigations, and both rows have `billable=true`. No dedupe.
- [ ] A follow-up with `follow_up_session_id` from the owner resumes the same `agent_session_id`. From another key it returns an error result (`permission_denied`).
- [ ] `get_investigation` with `wait_seconds` returns the final report once the fake run completes, while the call is waiting.
- [ ] Every response from these tools includes `ui_url` ending in `/investigations/{id}`.
- [ ] `wait_seconds` above the cap (Q3) is rejected with `invalid_argument`.

## Tests
- Unit (`tests/test_mcp_investigation_tools.py`, fake investigation service, injected clock): wait logic both ways, no dedupe, follow-up ownership, mode default, ui_url in every response.
- Live check (optional, unlocked): extend `scripts/mcp_check.py` to run `investigate` and `get_investigation` against the stack.
- No e2e change.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-MCP-005 | Resolve `start_investigation` shall create a billable deep investigation each time it is called. | R |
| REQ-MCP-014 | Traversal MCP `investigate` shall return the report when it completes within `wait_seconds`, and otherwise return the `session_id`. | T |
| REQ-MCP-015 | Traversal MCP `investigate` shall continue an existing investigation when given `follow_up_session_id`, for the same caller. | T |
| REQ-MCP-016 | Traversal MCP `read_investigation` shall wait for the report while the investigation runs. | T |
| REQ-MCP-017 | Traversal MCP `investigate` and `read_investigation` shall return a `ui_url` to the web app. | T |
| REQ-ENG-025 | The system shall run an MCP investigate call at lightning depth unless the caller sets mode to default. | T |
| REQ-ENG-026 | The system shall return the report from an MCP investigate call if it completes within wait_seconds, and otherwise return the session_id. | T |
| REQ-ENG-198 | The system shall let an MCP client check status and fetch the report of a running investigation by session identifier. | T |

## Notes
- QUESTION Q3: The cap for `wait_seconds`. The MCP client's tool timeout (INT-164, 30 s default, 300 s max) must be longer than the wait. Proposed cap 25 s. Confirm.
- Question: Depth modes (`triage`, `deep`, `auto`) belong to M13 (evals and models). This ticket only maps `lightning` and `default` to model config. Confirm this is enough for the epic. **Default (applies unless the owner objects):** map only `lightning` and `default` to model config; the rest are M13.
- Cross-epic: `billable` feeds M12 metering. M12 does not exist yet, so the flag is stored only.
