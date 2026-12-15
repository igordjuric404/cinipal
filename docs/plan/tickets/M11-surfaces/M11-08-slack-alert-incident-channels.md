---
id: M11-08
title: Incident and alert channels: follow-ups without mention, proactive findings, alert progress
epic: M11
priority: P1
status: todo
size: M
depends_on: [M05-03, M07-09, M11-03, M11-05]
reqs: [REQ-INT-150, REQ-INT-152, REQ-INT-153]
---

## Goal
Let incident channels run their investigation in the background, post evidence findings when proactive mode is on, answer thread follow-ups without a mention, and give alert-type channels a progress reply for alerts that match an auto-investigation filter.

## Current state
- Only channels with the `inc-` prefix are watched (`connector/app/flow.py` `on_channel_created`). The stand-in opens them from Grafana alerts (`standin/app.py` `open_incident`).
- The investigate turn posts the root cause and evidence once (`run_incident`, `root_cause_message`). No background follow-up and no proactive findings.
- The only follow-up route is an @mention (`flow.py` `on_mention`, `app_mention`). The manifest subscribes to `message.channels` but the handler does not answer thread replies.
- No channel types (Alert, Change event, General) and no proactive flag exist.

## Scope
- Table `slack_channel_settings` (org_id, channel_id, type `incident|alert|change_event|general`, proactive bool default false, auto_investigate_filter jsonb, updated_by, updated_at). Changing type or proactive needs the admin role.
- Incident channel, background: the existing `run_incident` investigation writes an `investigations` row (M11-03) and runs in the background. Nothing changes for the root-cause post.
- Proactive mode (INT-152): when `proactive=true`, the investigate turn may post up to `PROACTIVE_MAX_FINDINGS` evidence-backed findings (default 3). Each finding carries its timestamped evidence.
- Thread follow-up (INT-153): a `message.channels` or `message.groups` handler answers a thread reply in an incident channel with `proactive=true` when the thread parent is an investigation message. It ignores bot messages and subtypes (`channel_join`, `message_changed`, `message_deleted`).
- Alert channel (INT-150): a message in an alert-type channel that matches `auto_investigate_filter` gets a progress reply in its thread ('Investigating...'), then a reply with the investigation link when it completes. A non-matching alert gets no reply. The filter model is M08; this ticket uses the M08 filter shape with only the 'Investigate' value.

## Acceptance criteria
- [ ] In an incident channel with proactive on, a thread reply with no mention gets an answer in that thread. With proactive off, the same reply gets none.
- [ ] Bot messages and subtype messages never trigger the handler (routing test with fake events).
- [ ] Proactive posts stop at `PROACTIVE_MAX_FINDINGS` per incident.
- [ ] An alert-type channel with a matching alert gets progress then the link. A non-matching alert gets nothing (filter test).
- [ ] Changing channel type or proactive as a non-admin gets 403 `permission_denied`.

## Tests
- Unit (`tests/test_channel_settings.py`): type and proactive storage, admin rule.
- Unit (`tests/test_message_routing.py`): thread follow-up rule, bot and subtype filters, proactive on and off.
- Unit (`tests/test_alert_channel.py`): filter match, progress and completion messages.
- No e2e change. The judge and incident tests in `tests/test_judge_and_agent.py` must pass unchanged.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-150 | A Resolve Slack channel set to Alert type shall match alert messages to alerts and reply with progress for alerts matching an auto-investigation filter. | R |
| REQ-INT-152 | A Resolve Slack incident channel shall run a background investigation and, with Proactively share insights on, shall post evidence-backed findings. | R |
| REQ-INT-153 | Resolve shall reply to follow-up thread messages without a new mention in an incident channel with Proactively share insights on. | R |

## Notes
- Question: Proactive cadence. The spec gives no rate. Proposed cap 3 findings per incident, configurable. Confirm. **Default (applies unless the owner objects):** cap of 3, configurable.
- Cross-epic: the 'Investigate' filter value is an M08 item (alert filters Off / Investigate / Handle). This ticket must not change M08's model.
- Risk: CLAUDE.md says the judge button runs in `#incidents`. Routing changes must not touch the judge's `channel_created` handling.
- Soft link: M08-02 (alert filter model with the Investigate value); until then auto_investigate_filter uses the M05-03 filter with only the Investigate value.
