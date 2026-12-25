---
id: M02-07
title: Query guardrails and redaction refusal
epic: M02
priority: P1
status: todo
size: S
depends_on: [M02-05]
reqs: [REQ-GOV-273, REQ-GOV-276]
---

## Goal

Enforce, in the tool server, that telemetry queries are read only, bounded in duration, and bounded in the number of indices searched. Refuse to forward a response that a redaction rule covers when it cannot be redacted safely.

## Current state

- The helpers `agent/bin/cinipal-logs` and `agent/bin/cinipal-metrics` are read only (GET requests only, `curl --max-time 20`, `--limit` 1 to 1000, `--since` must match `^[0-9]{1,4}[smhd]$`). These checks live in bash and cover only the Loki path.
- No index-count cap (gap E10 in `docs/product/gaps/07-governance-identity-gaps.md`).
- `connector/app/messages.py` `redact()` and `redact_all()` run on every error text and on Slack messages. A failed redaction is not refused: `redact()` returns text even when it cannot be scanned, and nothing stops a forward.

## Scope

- Query checks in `tools/guards.py`, applied by the tool server for every telemetry connector: read-only (no write verbs; for Loki only `query_range`, `query`, `labels`, `label values`; for Prometheus only `query`, `query_range`, `series`, `labels`, `label values`), a maximum time range (env `TOOLS_MAX_RANGE`, default 24h) and a per-call timeout (20 s, as today).
- Index cap (D25): a call may select at most `TOOLS_MAX_INDICES` (default 5) distinct streams or indices. Do not hand-parse PromQL or LogQL: enforce the cap and read-only constraints via **typed query shapes** (structured tool arguments listing streams/selectors/indices, range, and filters) or upstream parser bindings.
- Redaction refusal (REQ-GOV-276): the tool server runs the redaction on the result before forwarding. If the redaction raises, the result cannot be parsed for scanning, or the redaction rule set is missing, the server refuses the response (`status: refused, reason: redaction_unavailable`) and returns no data. It never forwards the unredacted text.
- Refusals write an evidence row with `result_sha256 = null` and `refused = true` (table from M02-05; add the column in this ticket's migration).

## Acceptance criteria

- [ ] A Loki query with a range above `TOOLS_MAX_RANGE` is refused before the connector call (test).
- [ ] A query selecting 6 streams with the default cap is refused; 5 is allowed (test on the parser).
- [ ] A write verb or a non-query path is refused before any HTTP call (test with the verbs list).
- [ ] A redaction that raises makes the tool return `refused` and no body (test with a redactor stub that raises).
- [ ] A refusal writes one evidence row with `refused = true` and no result hash.
- [ ] The existing helper behaviour for `--since` and `--limit` is unchanged (the bash checks stay as the first line of defence).

## Tests

- Unit, `tests/test_guards.py` (new, pure functions, no network): range, index count, verbs, refusal on redaction failure.
- Unit, `tests/test_messages.py` (existing or new): `redact()` on a known marker still removes it (regression).
- Live (new, unlocked): `scripts/guard_check.py` against the running stack: an over-range query returns `refused`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-273 | Traversal shall run only read queries against telemetry systems, with query duration checks and a cap on how many indices may be searched at once. | T |
| REQ-GOV-276 | The Traversal Connector shall refuse to forward a response that a redaction rule covers when it cannot redact the response safely. | T |

## Notes

- Redaction before storage and the audit log are M06. This ticket only adds the refusal on the forward path.
- Question: What is the default for `TOOLS_MAX_RANGE` (24h proposed; the Loki window dispute in `docs/history/loop/TEST_DISPUTES.md` is about a 7-minute spacing of ask runs, not this limit)? **Default (applies unless the owner objects):** 24 h, as proposed. The Loki dispute concerns ask spacing, not this limit.
- Cross-epic: M06 owns redaction rules and their storage; M09 adds the Datadog and Elastic query parsers for the index cap.
