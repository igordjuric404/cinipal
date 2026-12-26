---
id: M12-05
title: Limit model with scopes, windows and values
epic: M12
priority: P1
status: done
size: M
depends_on: [M01-01, M12-03, M12-04]
reqs: [REQ-ENG-205, REQ-VIS-113, REQ-ENG-210, REQ-ENG-211, REQ-VIS-123, REQ-VIS-122, REQ-WF-183, REQ-ADM-028, REQ-ADM-030, REQ-WF-178, REQ-VIS-126]
---

## Goal

Store usage limits per org, member and Worker, in separate human, auto and worker classes, with daily and monthly windows in the org timezone. Changing a limit never resets the usage counted so far.

## Current state

- Only the judge has a limit: `JUDGE_DAILY_CAP` (default 30 per UTC day, `connector/app/judge.py` DEFAULTS line 53, `utc_day` line 77) and a cooldown. The judge saves its count in `judge-state.json`.
- No timezone setting, no monthly cycle, no org, member or Worker limit, no limit store, no usage counter table.
- `judge.py` `decide()` (line 168) returns `daily`, `cooldown`, `busy` or `ok` for judge starts only.

## Scope

- Postgres `limits`: `org_id`, `scope_type` (`org`, `member`, `worker`), `scope_id`, `trigger_class` (`human`, `auto`, `worker`), `window` (`day`, `month`), `value` (integer, or NULL for Unlimited), `updated_by`, `updated_at`. Changes write an audit event through the M12-01 helper.
- Postgres `usage_counters`: `org_id`, `scope_type`, `scope_id`, `trigger_class`, `window`, `window_start`, `used`. Incremented in the same transaction as the unit insert (M12-04). Limit changes never write this table.
- `window_start` in the org timezone: local midnight for `day`, local midnight on the 1st for `month`. Store the org timezone as an org setting (IANA name, default UTC).
- Value rules: `0` means block all covered usage; NULL means no limit; a value below current `used` is accepted and gives `headroom = false` with state `blocked_until_raised_or_reset`.
- `has_headroom(scopes, trigger_class)` returns the result and the scope and window that failed. Worker headroom requires both its daily and its monthly window to have headroom.
- Admin routes: `PUT /admin/limits` (control plane, Admin only). Move to `/api/v1/limits` when M11 lands.

## Acceptance criteria

- [ ] An Admin can set daily and monthly limits per trigger class; the value is stored with `org_id` (REQ-ENG-205, model part).
- [ ] Human, auto and worker limits are separate rows and counters; usage in one class never increments another (REQ-VIS-113).
- [ ] A limit below current usage is accepted, the admin page shows a warning, and `has_headroom` is false (REQ-ENG-210, REQ-VIS-126).
- [ ] A value of 0 gives no headroom for the covered class; NULL gives no limit (REQ-ENG-211, REQ-VIS-123).
- [ ] Changing a limit leaves `usage_counters.used` unchanged (REQ-VIS-122, REQ-ADM-028, REQ-WF-183).
- [ ] Day and month windows reset at local midnight in the org timezone, including across a DST change (REQ-ADM-030).
- [ ] A Worker has headroom only if both its daily and its monthly window have headroom (REQ-WF-178).

## Tests

- Unit: window math with `zoneinfo` for UTC, Europe/Berlin and America/New_York, including the DST day.
- Unit: headroom matrix over value (NULL, 0, below usage, above usage) and both Worker windows.
- Unit: counters survive a limit change (in-memory repository, then Postgres when available).
- Unit: the judge cap is untouched; `judge_check` and the e2e judge checks keep using `JUDGE_DAILY_CAP`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-205 | The system shall let an admin set a usage cap for each Worker mode, with daily and cycle limits, and block new investigations when either is reached. | T |
| REQ-VIS-113 | The usage limit model shall keep organization limits separate for human-triggered, auto-triggered and worker-triggered investigations. | T |
| REQ-ENG-210 | The system shall allow a limit to be set below current usage, with new investigations blocked until the limit is raised or the cycle resets. | T |
| REQ-ENG-211 | The system shall treat a 0 limit as blocking all new usage covered by it and an Unlimited limit as removing it. | T |
| REQ-VIS-123 | A limit set to 0 shall block all new usage it covers. | T |
| REQ-VIS-122 | Changing a limit shall not reset current usage. | T |
| REQ-WF-183 | Changing a limit does not reset current usage. | T |
| REQ-ADM-028 | Traversal changing a limit shall not reset current usage. | T |
| REQ-ADM-030 | Traversal Worker daily limits shall reset at the start of each day and cycle limits at the start of each month, in the configured timezone. | T |
| REQ-WF-178 | A Worker runs only while its daily and cycle limits both have usage available. | T |
| REQ-VIS-126 | A limit set below current usage shall warn the user and block new investigations until the limit is raised or the cycle resets. | T |

## Notes

- Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): Should `JUDGE_DAILY_CAP` migrate into this model as an org limit later? This ticket leaves it alone because `make e2e-judges` depends on it.
- Waits on decision D14 ([DECISIONS.md](../../DECISIONS.md)): Default org timezone. This ticket proposes UTC, which matches the judge today.
- The 'Unlimited' option is the NULL value; the UI label is Unlimited.
- Worker limits are read here, but Workers run in M15. WF-178 is enforced by the function, and M15 calls it.
- Soft link: M12-01 (audit helper for limit changes); until then limit changes write a plain event line to events.jsonl.
