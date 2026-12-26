---
id: M12-04
title: Investigation trigger classes and unit counting
epic: M12
priority: P1
status: done
size: M
depends_on: [M01-01, M12-02, M12-03]
reqs: [REQ-VIS-092, REQ-VIS-093, REQ-VIS-094, REQ-WF-115, REQ-GOV-214, REQ-GOV-215, REQ-VIS-096, REQ-ADM-027, REQ-WF-181]
---

## Goal

Classify each investigation as human-, auto- or worker-triggered from its source, count exactly one usage unit per new investigation, never count follow-ups again, and attach the person behind each investigation so member limits can be counted.

## Current state

- `connector/app/flow.py` `on_channel_created` (about line 153) starts `investigate` automatically for each alert channel. `run_incident` (line 188) runs it.
- `agent_started` (flow.py line 254) is written once per investigation and can serve as the unit event, but has no usage type.
- `ask_received` (flow.py line 493) carries `source` and `user`. `ask_outside` exists for mentions with no investigation. Mentions in incident channels are not metered.
- `connector/app/judge.py` counts started judge incidents per UTC day. That is not a usage type.
- Investigations carry no member identity. Only approval and ask events carry a Slack user id.

## Scope

- Add to the investigations table (M01): `trigger_class` (`human`, `auto`, `worker`), `trigger_source` (`slack_mention`, `slack_dm`, `web`, `api_user`, `api_service`, `alert`, `schedule`, `worker`), `starter_id` (person id, nullable), `parent_investigation_id` (nullable), `metered` (boolean).
- `classify_trigger(source, principal)` is the single place that sets the class. Alert and schedule starts are `auto`; a person's mention, DM, web start or API call with the person's credentials is `human`; Worker starts are `worker`.
- Usage unit: insert one `investigation` unit when a new investigation starts (in `run_incident` and the mention path when no investigation exists). A unique constraint on `(investigation_id)` on the unit table makes two types for one investigation impossible.
- Follow-ups: an ask or steer with `parent_investigation_id` set writes no unit. Its usage rows still link to the parent.
- Member attribution: `starter_id` is set only for person-started investigations. The member counter reads `starter_id` only, so alert and Worker investigations never count against a member.

## Acceptance criteria

- [ ] Each new investigation produces exactly one usage unit with one type; a second unit for the same investigation is rejected by the database (REQ-VIS-092).
- [ ] An @mention or DM ask in Slack, a web start and an API call with a user's credentials are classified `human` (REQ-VIS-093).
- [ ] An alert-channel investigation and a scheduled run are classified `auto` (REQ-VIS-094, REQ-WF-115).
- [ ] Worker starts are classified `worker` (REQ-GOV-214).
- [ ] A follow-up writes no new investigation unit and its tokens land on the parent investigation (REQ-VIS-096, REQ-GOV-215, REQ-ADM-027).
- [ ] Alert and Worker investigations never increment a member counter; a person's investigation always does (REQ-WF-181).

## Tests

- Unit: `classify_trigger` matrix over every source and principal kind.
- Unit: follow-up detection: a second ask on an investigation sets `parent_investigation_id` and writes no unit; a new ask with no open investigation writes one unit.
- Unit: the unit constraint, against the in-memory repository and, when Postgres is in the test compose, against Postgres (skipped without it, no network).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-092 | Every new investigation shall count as one unit against exactly one usage type: human-triggered, auto-triggered or worker-triggered. | T |
| REQ-VIS-093 | An investigation started from the web app, from an @mention or DM in Slack or Teams, or by an API or MCP call with a user's credentials shall count as human-triggered. | T |
| REQ-VIS-094 | An investigation started by an alert, a schedule, or a service-account API or MCP call shall count as auto-triggered. | T |
| REQ-WF-115 | Traversal scheduled investigations are metered as Auto-triggered. | T |
| REQ-GOV-214 | Traversal shall meter each new investigation in credits and classify it as Human-triggered, Auto-triggered or Worker-triggered by its source. | T |
| REQ-GOV-215 | Traversal shall not meter a follow-up to an existing investigation again. | T |
| REQ-VIS-096 | A follow-up to an existing investigation shall not be metered again. | T |
| REQ-ADM-027 | Traversal follow-ups to an existing investigation shall not be metered again. | T |
| REQ-WF-181 | A per-member limit counts only investigations with that person behind them, not alert or Worker investigations. | T |

## Notes

- Question: Is an @mention in an incident channel a follow-up (not metered, per REQ-VIS-096) or a new chat (metered as a billable chat)? This ticket treats it as a follow-up when an investigation exists in that channel. **Default (applies unless the owner objects):** no; it is a follow-up (REQ-VIS-096), not a new billable chat.
- Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): Is a judge-button incident (a press in `#incidents`) human-triggered (the press is a person's choice) or auto-triggered (the incident is a fake alert)? This ticket proposes `human`; the owner decides.
- Depends on M04 for person identity. Until M04 exists, `starter_id` holds the Slack user id.
- Workers (`worker` class) start in M15. This ticket adds the value and the classifier branch only.
- Soft link: M04-06 (Slack user mapped to an org person, for starter_id); until then starter_id holds the Slack user id, as above.
