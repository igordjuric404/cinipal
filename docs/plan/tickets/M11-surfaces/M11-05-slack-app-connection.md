---
id: M11-05
title: Slack app: fixed scopes, channels:join default and connected-state health
epic: M11
priority: P1
status: todo
size: S
depends_on: [M02-03]
reqs: [REQ-SLK-001, REQ-SLK-002, REQ-INT-149, REQ-INT-089]
---

## Goal
Make the Slack app a named integration with a fixed scope list, request channels:join by default with a manual-invite fallback, and show Slack as connected only after its health check passes.

## Current state
- `slack/cinipal.manifest.yaml` lists 15 bot scopes: app_mentions:read, channels:read, channels:join, channels:history, groups:read, groups:history, chat:write, chat:write.public, reactions:write, reactions:read, pins:write, pins:read, files:write, files:read, users:read. No user scope.
- Install is by manifest and env tokens (`SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`). No OAuth install flow.
- `connector/app/flow.py` `join()` calls `conversations_join`. A declined or failed join has no manual-invite path.
- `make preflight` checks tokens and scopes (CLAUDE.md), but there is no stored connected-state model. `GET :8070/healthz` reports only Socket Mode state.

## Scope
- Decide the bot scope list (see Notes). Keep it in one constant, `connector/app/slack_scopes.py`, and generate the manifest from it or test equality.
- Setting `SLACK_AUTO_JOIN` (default `1`). When `1`, the connector calls `conversations.join` for configured incident channels. When `0`, it never calls it.
- On a failed join (`not_in_channel`, `method_not_supported_for_channel_type`, `missing_scope`), post one instruction in the channel ("invite @cinipal to keep investigating"), set the channel to `needs_manual_invite`, and keep processing messages once the app has been invited.
- Table `slack_connections` (org_id, team_id, bot_user_id, scopes text[], status `connected|unhealthy|not_connected`, last_health_at, last_error). The integration tile reads this status.
- Health check, in the M02 connector `health()` interface: `auth.test` ok, Socket Mode connected, and `conversations.list` with `channels:read` ok. The tile shows connected only when all three pass. A failure sets `unhealthy` and stores the error.

## Acceptance criteria
- [ ] The manifest bot scope list equals the constant (set equality test). `channels:join` is in the list.
- [ ] With `SLACK_AUTO_JOIN=1`, a configured channel gets a `conversations.join` call. With `SLACK_AUTO_JOIN=0`, no join call is made (fake WebClient counts calls).
- [ ] A failed join posts the manual-invite message once, sets `needs_manual_invite`, and does not stop other channels from being processed.
- [ ] The tile is `connected` only when auth.test, socket and channels:read all pass. Any single failure gives `unhealthy` with the error text.
- [ ] `make preflight` and the health check report the same scope set (both read the constant).

## Tests
- Unit (`tests/test_slack_scopes.py`): manifest against constant.
- Unit (`tests/test_slack_join.py`): join ok, join declined, join with flag off, join for a second channel after one failure.
- Unit (`tests/test_slack_health.py`): each health input failing in turn, and the tile state transitions.
- No live Slack call in unit tests. The preflight target is a manual check (it stops the laptop connector, CLAUDE.md).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-SLK-001 | Resolve Slack install shall require a named App Integration, then Slack OAuth with 29 bot scopes and 1 user scope (`channels:read`). | R |
| REQ-SLK-002 | Resolve shall request `channels:join` by default and shall keep working when it is declined, by requiring a manual invite. | R |
| REQ-INT-149 | The Resolve Slack app shall request the 29 listed bot scopes and shall treat `channels:join` as optional and on by default. | R |
| REQ-INT-089 | A Traversal Slack integration shall pass its health check before the Slack tile is treated as connected. | T |

## Notes
- Waits on decision D8 ([DECISIONS.md](../../DECISIONS.md)): Scope count. The spec (A2.1.2, SLK-001 and INT-149) requires 29 bot scopes and one user scope (`channels:read`). That list is Resolve's product scope list. The repo manifest has 15. Decide which list Cinipal needs. The unit test follows the decided list.
- Waits on decision D8 ([DECISIONS.md](../../DECISIONS.md)): Adding scopes needs the workspace admin to reinstall the app. That is a human approval step, not something this ticket can do.
- Cross-epic: the health check uses the M02 connector `health()` interface. The M04 web tile reads the stored status.
- Soft link: M04-14 (Settings page and integration tile that read the status); until then the status is stored and read by the connector only.
