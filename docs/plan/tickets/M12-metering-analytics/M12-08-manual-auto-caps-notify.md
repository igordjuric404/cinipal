---
id: M12-08
title: Monthly auto cap, Block manual work and cap notifications
epic: M12
priority: P1
status: todo
size: M
depends_on: [M12-05]
reqs: [REQ-VIS-103, REQ-VIS-104, REQ-VIS-105, REQ-VIS-106, REQ-VIS-112, REQ-WF-114]
---

## Goal

Let an org admin cap automated work per month, pause it at the cap, and choose whether manual work is also paused. Notify the chosen Slack channel at configured thresholds and at 100%.

## Current state

- The only cap is the judge daily cap, which blocks manual button presses (`judge.py` lines 53 and 172). That is the opposite default from the spec.
- No `Block manual work` option, no monthly auto cap, no threshold notifications.
- No Run now and no personal API tokens exist yet (M11 and M15). Scheduled tasks are M15.
- `connector/app/flow.py` line 82 has the Slack post helper, which can be reused for notifications.

## Scope

- Org settings: `auto_monthly_cap` (limit row with `trigger_class=auto`, `window=month`), `block_manual_work` (boolean, default false), `cap_notify_channel` and `cap_thresholds` (default 80 and 100).
- `check_before_start` (M12-06) uses the manual rule: a manual start is refused only when `block_manual_work` is true and the manual limit has no headroom. A manual definition lives in one table: chats, investigations, tasks, incidents, Run now, personal API and MCP.
- Auto pause: when the auto monthly cap is reached, new auto starts are refused with `cap_monthly` until the next month start in the org timezone or until the cap is raised.
- Notifications: a `cap_notifier` checks counters after each unit insert, posts once per threshold per window using a `cap_notifications` dedupe row, and posts at 100%.
- Scheduled runs: a helper `scheduled_run_allowed()` returns false at the auto cap. M15 calls it. Run now uses the manual rule.

## Acceptance criteria

- [ ] An Admin can set a monthly auto cap; a non-admin gets 403 (REQ-VIS-103).
- [ ] At the cap, new auto investigations are refused and resume at the next month start in the org timezone or when the cap is raised (REQ-VIS-104).
- [ ] With `block_manual_work` false, a manual investigation still runs when the auto cap is reached (REQ-VIS-105).
- [ ] With `block_manual_work` true, manual chats, investigations, tasks, incidents, Run now and personal API and MCP calls are refused (REQ-VIS-106).
- [ ] A scheduled task run is skipped at the cap; Run now proceeds unless `block_manual_work` is set (REQ-WF-114).
- [ ] A notification is posted once at each configured threshold and once at 100%, only to the chosen channel, and never repeated in the same window (REQ-VIS-112).

## Tests

- Unit: the manual/auto matrix over `block_manual_work` and headroom states.
- Unit: threshold crossing and dedupe, with a fake clock and a fake Slack client.
- Unit: `scheduled_run_allowed` at the cap and below it.
- Unit: the 403 for a non-admin cap write.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-103 | An organization administrator shall be able to set a monthly cap on automated work. | R |
| REQ-VIS-104 | Reaching a cap shall pause new automated work until the month ends or the cap is raised. | R |
| REQ-VIS-105 | A cap shall not block manual work unless the Block manual work option is set. | R |
| REQ-VIS-106 | With Block manual work set, a cap shall also pause manual chats, investigations, tasks, incidents, manual Run now, and personal-token API and MCP use. | R |
| REQ-VIS-112 | Cap notifications shall fire at configurable percentage thresholds and at 100%, and shall go to one chosen Slack channel. | R |
| REQ-WF-114 | Credit caps pause scheduled task runs; manual Run now continues unless Block manual work is set. | R |

## Notes

- Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): Should the judge's daily cap be kept as it is, or does the org now have two caps for the same button? This ticket keeps the judge cap unchanged.
- Question: Default thresholds: 80% and 100% are proposed here; the spec leaves the percentages to the admin. **Default (applies unless the owner objects):** 80% and 100%, as proposed.
- Tasks, Run now and personal API tokens are not built yet. The matrix is tested through the helper; the call sites arrive with M15 and M11.
- Soft link: M11-01 (versioned REST path for the limits routes); until then the routes stay under /admin/limits.
