---
id: M14-01
title: Raw telemetry retention limited to active investigations
epic: M14
priority: P1
status: done
size: M
depends_on: [M02-05, M06-02]
reqs: [REQ-ENG-153]
---

## Goal
Keep customer telemetry only while an investigation needs it: query observability systems live, keep the findings and the evidence ledger, and delete the raw tool output that Claude Code writes into each incident's session volume once the investigation has closed.

## Current state
- Queries are live and read-only. `agent/bin/cinipal-logs` calls Loki `query_range` (GET only); `agent/bin/cinipal-metrics` queries Prometheus. Nothing is cached by the helpers themselves; their output goes to stdout inside the agent container.
- Each incident has its own volume `cinipal-agent-state-<channel id>`, mounted at `/state` (`connector/app/agent.py`, line 37). Claude Code keeps session files and long tool outputs under `/state/claude/projects/`. `agent/bin/cinipal-agent` (the deny list comments) says these are readable by the agent on purpose, so a turn can read a long tool output back.
- No code deletes these files or volumes. Volumes survive `make down` and are removed by hand only.
- `connector/app/flow.py` keeps the `cinipal_result` JSON (findings, citations, excerpts) in `events.jsonl` (`connector-data`). That is not raw data and stays.
- The `ask` turn depends on the investigate session (`session_id` in the input), so a deleted session must give a clear message, not a crash.

## Scope
- `connector/app/retention.py`:
  - Marks an incident closed when it is resolved, archived, judged ended (judge tier) or hit the hang timeout (events already logged).
  - After `RAW_RETENTION_HOURS` (new config key, default 24) on a closed incident, deletes everything under `/state/claude/` in its volume except the session id file, using a short `docker run --rm -v cinipal-agent-state-<id>:/state busybox rm -rf` (the same pattern as `connector/app/agent.py`).
  - Sweep runs at connector start and then hourly. `make retention-sweep` runs it once by hand.
- `ask` after a sweep: the connector posts "The raw data for this investigation was deleted under the retention rule. Use the report; start a new investigation for new data." and does not start an agent turn.
- Raw output is never written by the connector: a test asserts that no connector path writes Loki or Prometheus response bodies to `/data`.
- Document the rule and the default in `docs/deploy.md` and in the connector README.

## Acceptance criteria
- [ ] An investigation that has not closed is never swept (test: open incident, sweep, files still present).
- [ ] A closed incident past the window has no files under `/state/claude/` after the sweep (fake docker runner test).
- [ ] The `cinipal_result` for that incident is still in `events.jsonl` after the sweep (test).
- [ ] `RAW_RETENTION_HOURS` changes the window; 0 means delete at close (test).
- [ ] `ask` on a swept incident posts the retention message and makes no agent call (test with a fake runner).
- [ ] The connector never writes Loki or Prometheus response bodies to `/data` (test scanning `connector/app/` for writes of `query_range` output).
- [ ] `make test` and `make lint` pass.

## Tests
- Unit (`tests/test_retention.py`, no network, no real Docker): closed and open incident cases; window handling; `ask` path; scan of write sites.
- Live check, unlocked: `scripts/retention_check.py` run through the `scripts` mount after one real incident, to list the files under `/state/claude/` before and after the sweep. Manual, needs the stack.
- No locked test is changed.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-153 | The system shall query the customer's observability systems at runtime and not retain raw data beyond active investigations. | R |

## Notes
- Gap-map note: queries are live, but "raw tool output stays in session files of cinipal-agent-state volumes with no retention rule".
- Depends on M02 for the evidence ledger (query, range and result hash, not the rows). The ledger is what remains after the sweep.
- Depends on M06 so that any text kept after the sweep (findings, excerpts) is redacted before storage.
- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): Is 24 hours the right default after close? The `ask` turn and the judge's follow-up may need the session for longer. The owner should set the value.
- Waits on decision D15 ([DECISIONS.md](../../DECISIONS.md)): Does "active investigation" end at report posting, at resolve, or at archive? The ticket assumes resolve or archive, whichever is first, plus the hang timeout.
- Risk: the exact file layout under `/state/claude/` (session jsonl, tool-results) must be confirmed against a real run before the sweep path list is final. Do not guess the paths in code without checking one run.
- Soft link: M01-01 (closed-incident marker in Postgres); until then the event log marks closed incidents.
