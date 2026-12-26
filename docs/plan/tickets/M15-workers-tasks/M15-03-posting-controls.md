---
id: M15-03
title: Incident posting controls - proactive switch, pinned summary, mentions always answered
epic: M15
priority: P1
status: done
size: M
depends_on: []
reqs: [REQ-WF-046, REQ-WF-047, REQ-WF-048]
---

## Goal

Give each incident channel a proactive-posting switch and an auto-pin setting for its one agent summary message. Mentions are answered whatever the switches say.

## Current state

- `connector/app/flow.py` `run_incident` posts a status message and keeps its timestamp in `status_ts`, then updates it in place with `self.update` (around lines 188 to 235). Milestones are also posted with `self.post` (`post` at about line 82, `update` at about line 86). Nothing checks a setting; every milestone posts.
- `pins_add` is used only in `connector/app/judge.py` (around line 493) for the judge hub message in `#incidents`. No incident summary is pinned.
- Mentions: `flow.py` `_handle_mention` posts "Looking..." in the thread via `reply`, then `answer_question` updates it. A mention outside an `inc-` channel gets `M.ask_outside_message()`. Mentions in an `inc-` channel without a session get a "no session" reply. These paths already answer mentions; they must stay that way.
- No per-channel settings store exists.

## Scope

- Table `channel_settings` (M01): `channel_id`, `org_id`, `proactive_posting` (bool, default true), `pin_summary` (bool, default false), `updated_by`, `updated_at`. Until M01 lands, write `channel_setting` events and read the latest one in `restore()`.
- Setting control: two buttons on the summary message ("Proactive posting: on/off", "Pin summary: on/off"), action ids `setting_proactive` and `setting_pin`, handled in `connector/app/main.py` next to the existing action handlers. Any channel member may change them, and the change is logged with the user id.
- Gate: `Flow.post` takes a `proactive: bool = True` argument. Milestone posts in `run_incident` and `agent_turn` pass `proactive=True`; when the channel's `proactive_posting` is false, they are dropped (logged as `post_skipped`). The summary message is always updated, never dropped. `reply` (mention answers) never passes through the gate.
- Pin: when `pin_summary` is true, after the summary is created call `pins_list` to check, then `pins_add`. When it turns off, `pins_remove`. Reuse the list-then-act pattern from `judge.py` (lines 465 to 509).
- Mention answers: explicit code path with a comment that says why the gate is not applied.

## Acceptance criteria

- [ ] With proactive posting off, a test with a fake WebClient shows that an incident produces only the summary message (created once, then updated) and any mention replies (REQ-WF-047).
- [ ] With proactive posting off, a mention in an `inc-` channel with a session is answered in the thread (REQ-WF-046).
- [ ] A mention in an `inc-` channel without a session still gets the "no session" reply, with the switch on or off (REQ-WF-046).
- [ ] Exactly one summary message exists per incident; later milestones use `chat_update` on it (REQ-WF-048).
- [ ] With `pin_summary` on, the summary is pinned once; a second run does not pin it again (pins_list check). Turning it off unpins it (REQ-WF-048).
- [ ] Both settings are per channel and survive a connector restart.
- [ ] Each setting change is written as an event with the user id.
- [ ] The judge hub pin in `#incidents` is unaffected (test asserts judge code path is not touched).

## Tests

- New unit tests `tests/test_posting_controls.py`: fake WebClient counts `chat_postMessage`, `chat_update`, `pins_add`, `pins_remove`, covering each acceptance line. No network.
- Existing `tests/` must stay green (`make test`); `make lint` must pass.
- No e2e change. The owner runs `make e2e` (locked) after the change to confirm the happy path.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WF-046 | Resolve and Traversal answer every @mention in an incident channel, regardless of quiet settings. | R,T |
| REQ-WF-047 | Proactive posting is a switch: when off, Resolve posts only its agent summary and mention replies. | R |
| REQ-WF-048 | Each incident has one agent summary message, updated in place, and pinned in Slack when the pin setting is on. | R |

## Notes

- Cross-epic: the pinned living summary is in M11 Slack v2 scope. M11 provides the generic pin API and the summary; this ticket adds the incident setting that drives it. Coordinate so only one code path pins.
- M08 (triage) adds shadow and humans-take-precedence rules that may also gate posting later. Not in this ticket.
- Settings buttons must be redacted by `messages.redact_all` like every other post.
- Soft link: M01-01 (channel_settings table); until then the channel_setting events hold the state, as above.
- Soft link: M11-08 (summary and pin API that M11 owns); until then this ticket adds the pin calls and M11-08 reuses them.
