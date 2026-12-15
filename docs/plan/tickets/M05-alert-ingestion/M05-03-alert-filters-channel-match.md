---
id: M05-03
title: Alert filters, wildcard channel match and on-demand investigation
epic: M05
priority: P1
status: todo
size: M
depends_on: [M05-01, M05-02]
reqs: [REQ-INT-131, REQ-INT-132, REQ-SLK-007]
---

## Goal

Decide per alert whether it is investigated automatically, using `alert_filters` rules, and let a person investigate any other alert on demand with `@Cinipal /rca`; channel matching uses `*` and `?` wildcards and the auto-join webhook.

## Current state

- `standin/app.py` `open_incident()`: every firing alert opens a channel. No filter table.
- `connector/app/flow.py` `on_channel_created()` (about line 153): match is `name.startswith(PREFIX)` (`PREFIX` from `INCIDENT_CHANNEL_PREFIX`). No wildcard, no auto-join webhook.
- `connector/app/flow.py` `on_mention()` / `_handle_mention()` (about lines 443 and 467): a mention works only in an incident channel with an investigate session. No investigation of an alert that has no channel.
- `connector/app/judge.py` and `runbook.py` also test the prefix (`judge.py` lines 614 and 639).

## Scope

- Table `alert_filters(id, org_id, connection_id, position, match jsonb (labels, name, severity, source), auto_investigate boolean, slack_channel_pattern text, created_at)`. `auto_investigate` is `Investigate` or `Off` in this epic; `Handle` is added in M08.
- Evaluation: first matching filter in `position` order decides. An alert with no matching filter, or whose filter has `auto_investigate = false`, is stored with `investigable = true` and gets no channel.
- Slack alert channel decides where the bot responds: `slack_channel_pattern` with `*` and `?` wildcards (converted to a regex with `re.escape` for the rest), matched against the channel name. Prefix matching (`INCIDENT_CHANNEL_PREFIX`) stays as the default pattern `inc-*`.
- Channel start: `on_channel_created` starts investigation only when a pattern matches or the auto-join webhook (M05-02) fired for that channel.
- On-demand: `@Cinipal /rca <alert id or fingerprint>` in any watched channel starts an investigate job (M01-02) for an alert with `investigable = true`, and reuses the investigate step; output goes to the thread.
- `standin` keeps creating channels for the demo, but `open_incident` moves its decision to the filter rules (default filter for the demo connection: `auto_investigate = true`).

## Acceptance criteria

- [ ] An alert whose labels match a filter with `auto_investigate = true` opens a channel; one matching no filter opens none and is stored `investigable`.
- [ ] A filter with `auto_investigate = false` stops auto-investigation for the alerts it matches.
- [ ] Pattern `inc-*` matches `inc-0001-stalePrices`; pattern `ops-?-alerts` matches `ops-a-alerts` and not `ops-ab-alerts`; regex characters in a pattern are literal.
- [ ] `@Cinipal /rca <fingerprint>` on an `investigable` alert starts exactly one investigate job and replies in the thread; on a non-investigable alert it answers that the alert has no filter match.
- [ ] `on_channel_created` for a channel that matches no pattern records `channel_seen` and does not start a turn.
- [ ] Locked e2e incident path (channels named with the prefix) still runs.

## Tests

- Unit tests in `tests/`: wildcard-to-regex conversion (escaping), filter order, default filter, `/rca` parsing, `investigable` rule.
- New unlocked `scripts/filter_check.py` with the test Slack workspace: one matching and one non-matching alert, `/rca` on the second.
- Locked e2e unchanged; `tests/test_consistency.py` must still pass (no kind id in `connector/` or `agent/prompt-*.md`).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-131 | A Resolve alert filter shall decide which alerts are auto-investigated, and a Slack alert channel shall decide where Resolve responds. | R |
| REQ-INT-132 | A Resolve alert that matches no filter, or whose filter has auto-investigation disabled, shall be investigable on demand with `@Resolve /rca`. | R |
| REQ-SLK-007 | Resolve shall start an incident investigation when a channel name matches an incident pattern with `*` and `?` wildcards, or when an auto-join webhook fires. | R |

## Notes

- Cross-epic: M08 (filter values Off / Investigate / Handle, shadow mode, paging), M11 (Slack slash commands and mentions), M05-02 (auto-join).
- Naming: the spec uses the product name "Resolve" and `@Resolve /rca`; this product is Cinipal, so the command here is `@Cinipal /rca`. Waits on decision D13 ([DECISIONS.md](../../DECISIONS.md)): Confirm the command name.
- Question: A mention with `/rca` in a channel with no matching pattern: allowed or refused? This ticket assumes allowed, with the alert named in the mention. **Default (applies unless the owner objects):** allowed, with the alert named in the mention.
