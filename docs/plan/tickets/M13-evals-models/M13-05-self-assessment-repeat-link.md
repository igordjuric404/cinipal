---
id: M13-05
title: Post-incident self-assessment and repeat-work link
epic: M13
priority: P1
status: done
size: M
depends_on: [M13-02]
reqs: [REQ-KNW-135, REQ-KNW-136, REQ-KNW-138]
---

## Goal
After each incident the agent posts a short self-assessment (was the root cause right, what data was missing, what would have been faster); the assessments and approved corrections feed a review queue for the tuning pipeline; and when an alert repeats earlier work, the channel is told and linked to it instead of investigating again.

## Current state
- No self-assessment turn. `cinipal-agent` accepts `investigate`, `verify`, `ask` and `runbook` only (`agent/bin/cinipal-agent`, `case` near line 33). `agent/prompt-runbook.md` and `agent/schema-runbook.json` cover the draft after "Recovered"; `connector/app/runbook.py` (516 lines) drives it.
- Approved runbook edits reach later investigations through `/kb`: `connector/app/kb.py` `save_runbook()` (line 278) writes the runbook and moves the old version to `runbooks/history/`; `save_note()` (line 317) adds the incident note.
- "Seen before" is shown in `connector/app/messages.py` `root_cause_message()` (lines 208 to 223). It is computed by `kb.seen_before()` (line 249) after the investigation has run, and shows only a count and a source path. No channel link. No investigation is skipped.
- Each `agent_started` and `agent_finished` is logged to `events.jsonl` (`connector/app/flow.py`). The stand-in keeps incident records in `standin-data` (`incidents.json`).
- The agent mounts `/kb` read-only (`connector/app/agent.py`). Only a click may write the KB.
- `agent/fixtures/` is a locked path; a replay fixture for a new turn must not go there.

## Scope
- New `review` turn:
  - `agent/prompt-review.md`, `agent/schema-review.json`: fields `root_cause_right` (`yes`, `no` or `unknown`), `root_cause_reason`, `missing_data` (list), `faster_path` (list), `confidence`.
  - `cinipal-agent` accepts `review` with a 120 s limit and resumes the investigate session. The `case` line and the `limit` table change.
  - Replay fixture `evals/fixtures/replay-review.jsonl`; the agent image copies it (change the Dockerfile `COPY`, not `agent/fixtures/`).
  - Runs after the runbook turn (or after the incident closes, if no runbook was drafted).
- Connector:
  - `connector/app/messages.py` `review_message()`: a short Slack block for the channel.
  - `connector/app/flow.py`: starts the `review` turn; logs `self_assessment` to `events.jsonl` and appends the record to `/data/assessments.jsonl`.
  - `connector/app/main.py`: `GET /assessments?since=<iso>` (read-only).
- Tuning feed (REQ-KNW-136): `evals/tuning_queue.py` reads `/assessments` and the `runbooks/history/` diffs, and writes `evals/queue/<id>.yaml` as draft candidate cases or prompt notes. Nothing is applied automatically; a person approves each item.
- Repeat-work link (REQ-KNW-138):
  - Before the `investigate` turn, the connector checks the alert's rule name against the incident notes in `/kb/incidents` (front matter `alert:` and `runbook:`) and the open-or-recent incidents in the stand-in.
  - On a match: post "Repeats earlier work: <channel permalink> (<runbook path>)" and do not start `investigate`. The investigation can be started again from a button (`Investigate anyway`).
  - `connector/app/messages.py` gets `repeat_message()`.

## Acceptance criteria
- [ ] A `review` turn runs after a recovered incident and posts a self-assessment with the three fields; `events.jsonl` gets `self_assessment`.
- [ ] A self-assessment with `root_cause_right: no` is written to `evals/queue/` as `status: draft` and does not change `/kb`, `agent/prompt-*.md` or any case file (test).
- [ ] An alert whose rule matches a prior incident note with the same runbook posts the repeat message with the earlier channel's link and starts no `investigate` turn (test with a fake agent runner: zero calls).
- [ ] A repeat match with no earlier channel permalink still posts the repeat message, with the runbook path only (test).
- [ ] `Investigate anyway` starts a normal investigation (test).
- [ ] The `review` turn cannot write to `/kb` (mount is read-only; test asserts the `docker run` flags).
- [ ] No file under `agent/fixtures/` or `e2e/` is changed.

## Tests
- Unit (`tests/test_assessments.py`, `tests/test_repeat_detection.py`, extend `tests/test_messages.py`): queue writer; repeat matching on temp KB; message blocks; no agent call on repeat.
- Replay: `AGENT_MODE=replay` with `evals/fixtures/replay-review.jsonl` (new unlocked file).
- Live check, unlocked: `scripts/review_check.py`, run through the `scripts` mount (see CLAUDE.md). Manual; uses the test Slack workspace only.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-135 | After each incident, have the agent post a self-assessment covering whether the root cause was right, what data was missing and where it could have been faster. | T |
| REQ-KNW-136 | Feed the self-assessments and approved corrections into the team's tuning pipeline. | T |
| REQ-KNW-138 | Tell the channel when an alert repeats earlier work and link to that work instead of investigating again. | T |

## Notes
- Gap-map notes: self-assessment is missing; the runbook turn writes only a draft; the "Seen before" message has no link and no skip.
- Cross-epic: REQ-KNW-137 (reuse a finding for a related alert) and REQ-KNW-139 (pass alert learning to the incident worker) are not in this slice. M10 (knowledge v2) and M15 (workers) own them.
- Cross-epic: M05 supplies alert fingerprint dedupe, which may replace the rule-name match. Use it when M05 has landed.
- Waits on decision D20 ([DECISIONS.md](../../DECISIONS.md)): On a repeat match, should the investigation be skipped entirely, or should a short `verify` run confirm the same cause still holds? The spec says "instead of investigating again", so skip is the default here.
- Waits on decision D20 ([DECISIONS.md](../../DECISIONS.md)): How is a "repeat" defined when the same alert fires for a different cause? Rule name plus runbook is a weak key; the owner should say whether the matched runbook's fix must also still apply.
- Risk: a self-assessment is written by the model and may flatter it. Its value for tuning depends on the human review in `evals/queue/`.
- Soft link: M05-01 (alert fingerprint dedupe that may replace the rule-name match); until then the rule name plus runbook match, as above.
