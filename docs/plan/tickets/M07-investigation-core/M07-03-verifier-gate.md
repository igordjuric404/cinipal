---
id: M07-03
title: Verifier gate: check, discard, reproduce
epic: M07
priority: P1
status: done
size: M
depends_on: [M04-09, M06-02, M07-01, M07-02]
reqs: [REQ-ENG-059, REQ-ENG-060, REQ-ENG-061]
---

## Goal
Before an investigation result is posted, a verifier checks each hypothesis against production evidence, re-runs the
queries behind the root cause, and discards any conclusion that does not reproduce. Only verified conclusions reach
the channel.

## Current state
- Evidence rules are in `agent/prompt-investigate.md` step 4 (excerpts copied exactly, metric point required) and
  `agent/schema-investigate.json` (`evidence` minItems 1). These are instructions to the model, not checks.
- `connector/app/flow.py` `run_incident` posts `result` as given (line 214). Nothing checks that an excerpt appears in
  the helper output.
- `agent/prompt-verify.md` re-queries the alert metric after a fix only. It does not reproduce the root-cause evidence.
- `agent/bin/cinipal-logs` and `cinipal-metrics` print the lines; the connector does not keep them.

## Scope
- Code check in the connector (new `connector/app/verify.py`): for each evidence item, confirm that the excerpt is a
  substring of one line of the original redacted result retained in the evidence ledger. Keep the hash for integrity, not as a substitute for the result. A missing
  excerpt marks the evidence `unverified`.
- Verifier turn `verify-findings` (new prompt `agent/prompt-verify-findings.md`, schema `agent/schema-verify-findings.json`):
  re-runs each root-cause query with the same time range and returns `reproduced: true|false` with the new result hash.
- Discard rule: a hypothesis with no reproduced evidence, or with an unverified excerpt, is set to `open` with reason
  "not verified" and is removed from the posted root cause. If no hypothesis verifies, the investigation posts
  "no verified root cause" with the ruled-out list and confidence `low` (flagged by M07-06).
- Re-run uses the read-only tool server only (no writes, M02 policy).
- Existing `verify` turn after a fix is unchanged; the new turn is separate.
- Apply M06 redaction before import or persistence. M04-09 purges raw evidence copies from Postgres and agent volumes 24 hours after close (D11). Keep redacted citation summaries and metadata separate from audit and Action History records, which expire after 30 days.

## Acceptance criteria
- [ ] An excerpt that is not a substring of a stored helper line marks its evidence `unverified` (unit test with a fake ledger).
- [ ] A matching excerpt verifies against the stored redacted result; a hash-only record or a missing result cannot verify the excerpt.
- [ ] The verifier re-run returns `reproduced` per root-cause query; a non-reproduced root cause is not posted as a finding.
- [ ] A discarded conclusion is stored (status and reason) and never posted to Slack as a finding.
- [ ] The verifier cannot run a write tool (a test asserts the tool list is read-only).
- [ ] The post is delayed until the verifier finishes; the status line says "verifying".
- [ ] If verification fails with a turn error, the result posts with confidence `low` and the reason, not as verified.

## Tests
- Unit: excerpt-substring check, including time and service prefix stripped (the prefix format of the helper output).
- Unit: discard rule and the "no verified root cause" branch.
- Unit: read-only tool list for the verifier.
- Live check (new unlocked script `scripts/verify_check.py`): one fault, verifier reproduces the metric point.
- Do not change `e2e/` or `agent/fixtures/replay-verify.jsonl` (locked). The existing verify replay must still pass.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-059 | The system shall run a verifier that checks each hypothesis against production evidence before the result is reported. | R |
| REQ-ENG-060 | The system shall discard any conclusion that fails verification and not report it as a finding. | R |
| REQ-ENG-061 | The system shall allow a verifier to re-run the queries behind a conclusion to reproduce it before the conclusion is stood behind. | R |

## Notes
- The name `verify` is already used for the post-fix turn. The new turn must have another name (`verify-findings`) so the locked replay and the `verify` path stay as they are.
- Question: When verification discards the only candidate, should the bot still post the root cause as "unverified" for a person to judge, or post only "no verified root cause"? The spec says discard; this ticket follows the spec and asks the owner to confirm. **Default (applies unless the owner objects):** "no verified root cause", as the spec says.
- Dependency on M02: the evidence ledger (query, range, redacted result and hash) is required. Do not fall back to raw turn logs.
