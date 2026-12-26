---
id: M08-06
title: Alert-thread replies, verdicts and corrections
epic: M08
priority: P1
status: review
size: M
depends_on: [M08-05, M05-04]
reqs: [REQ-ENG-006, REQ-ENG-096, REQ-WF-025, REQ-WF-026, REQ-WF-028, REQ-WF-037, REQ-VIS-027, REQ-VIS-028]
---

## Goal

Answer each alert in its own alert thread, not in the incident channel top level. Each alert gets one verdict (Address Now, Address Soon or Alert Needs Update), shown as a reaction so a channel can be scanned by urgency. A person can correct the verdict by mentioning the bot in the thread, and the investigation runs again when the new context changes the picture.

## Current state

- Replies go to the incident channel, not the alert thread. `connector/app/flow.py` `post` (line 82) and `reply` (line 439) post into the incident channel. Root cause and fix are top-level posts (`flow.py` `run_incident`).
- Ask replies are threaded (`flow.py` `reply`, `on_mention`), but they only answer questions. Mention turn only answers (`_handle_mention`, `agent/prompt-ask.md`). No re-investigate path.
- No verdict field exists in `agent/schema-investigate.json`. No reaction is posted.
- `connector/app/main.py` reacts only to `channel_created`. There is no alert-channel watch. A root cause post for an alert in an alert-type channel is not made.
- `standin/app.py` `open_incident` (line 247) posts the incident opener into the channel it creates.

## Scope

- Add `verdict` (`address_now` | `address_soon` | `alert_needs_update`) to `agent/schema-triage.json` and `agent/schema-investigate.json`. The verdict is derived from telemetry (cinipal-logs, cinipal-metrics), prior investigations (`kb.py` seen-before), linked tickets (input when M18 lands) and channel discussion. Frequency alone is not a valid input (VIS-027, WF-026). Add a prompt line that forbids frequency-only verdicts.
- Post the investigation reply into the alert's own thread (`thread_ts` = the alert message's `ts`) for every alert of an Alert-type channel (ENG-006, WF-037, ENG-096). Keep the root cause and fix proposal in the same thread as the triggering message (ENG-096).
- Add a reaction (`:red_circle:`, `:large_orange_circle:`, `:white_circle:` or agreed emoji) for the verdict. Change the reaction when a correction changes the verdict (VIS-028, WF-025).
- Add a mention path in alert threads: `@Cinipal` in the thread with a correction (for example "this is a known maintenance window") sets a `correction` note and re-runs the investigation when the new context changes the picture (WF-028). Detect change by comparing the new context to the stored investigation.
- Keep mention-only Q&A (`ask`) working as today for non-correction messages.

## Acceptance criteria

- [ ] Each Alert-type channel alert gets one reply in its own thread, containing the root cause and fix proposal (ENG-006, WF-037, ENG-096).
- [ ] Each investigated alert gets exactly one verdict from the three values (WF-025, VIS-027).
- [ ] The verdict reaction matches the verdict and is updated when the verdict changes (VIS-028, WF-025).
- [ ] A verdict based only on alert frequency is rejected by the schema check or a test (WF-026, VIS-027).
- [ ] A correction by mention in the alert thread records the correction and re-investigates when the new context changes the picture (WF-028).
- [ ] A mention that is only a question does not re-investigate (WF-028 scope).
- [ ] Replies in the alert thread work in Slack. Teams is out of scope (M18).

## Tests

- Unit tests in `tests/`:
  - Schema: verdict enum; rejects a frequency-only input (a test case that has no telemetry input).
  - Thread selection: `thread_ts` is the alert message ts; the root cause message uses it.
  - Reaction mapping from verdict to emoji, and the update path on change.
  - Correction detection: a correction with a changed context re-investigates; a question does not.
- `tests/test_consistency.py`: the verdict enum must agree across schema, prompt and messages.
- Replay: use an unlocked replay file for the correction turn. Do not edit `replay-investigate.jsonl`, `replay-verify.jsonl`, or any `e2e/` script.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-006 | The system shall post an investigation reply in the thread of each matching alert in an alert-type Slack or Teams channel. | R |
| REQ-ENG-096 | The system shall post the investigation summary into the same thread as the triggering message. | R,T |
| REQ-WF-025 | Alert Workers reply in each alert's own thread and react with one verdict: Address Now, Address Soon, or Alert Needs Update. | T |
| REQ-WF-026 | A verdict is derived from telemetry, prior investigations, linked tickets and team discussion, not from alert frequency. | T |
| REQ-WF-028 | A user corrects a verdict by replying @Traversal in the thread, and the Worker re-investigates when the new context changes the picture. | T |
| REQ-WF-037 | Resolve replies in the alert thread for every investigated alert. | R |
| REQ-VIS-027 | Each alert verdict shall be one of Address Now, Address Soon or Alert Needs Update, and shall come from current telemetry, prior investigations, linked tickets and team threads, not from alert frequency. | T |
| REQ-VIS-028 | An Alert Worker shall react to each alert with its verdict so that a channel can be scanned by urgency. | T |

## Notes

- Depends on M08-05 (triage outcome) and on M05 (alert message ids in the thread). The alert message is posted by standin; the connector needs its `ts` for threading.
- Cross-epic: "linked tickets" and "team threads" as verdict inputs need M18 (Jira, Linear) and M10 (knowledge). Until then the verdict uses telemetry, prior investigations and the channel's own discussion only.
- Cross-epic: the @-mention path overlaps M11 (Slack v2: DMs, pinned summary). Keep the thread behaviour here and leave DMs to M11.
- Verdict vs triage outcome: see the QUESTION in EPIC.md. The plan keeps the two fields separate.
- Locked-test risk: changing the investigate posting path changes what `e2e/happy_path.py` sees. Check the locked tests' expected posts before merging. If they assert top-level posts, the thread change needs a new unlocked test instead of a locked edit.
- Soft link: M07-09 (thread follow-ups that continue the same investigation); until then a correction starts a fresh investigate run in the alert thread.
