---
id: M08-03
title: Alert channel intake: auto-join webhook and wildcard rules
epic: M08
priority: P1
status: todo
size: M
depends_on: [M08-02, M05-03]
reqs: [REQ-ENG-014, REQ-ENG-015, REQ-ENG-016, REQ-ENG-018, REQ-WF-034, REQ-WF-043, REQ-WF-044]
---

## Goal

Replace the fixed `inc-` prefix with a channel rule table. Cinipal joins an incident channel from an authenticated webhook, or when invited, or when a new channel matches a wildcard pattern. Each channel has a type (Alert, Change event, General), and only Alert channels auto-investigate.

## Current state

- `connector/app/flow.py:28` `PREFIX` comes from `INCIDENT_CHANNEL_PREFIX` (default `inc-`). `on_channel_created` (line 153) checks `name.startswith(PREFIX)` (line 158). This is the only trigger.
- `connector/app/main.py:48` handles the Slack `channel_created` event over Socket Mode. There is no channel-type check and no token check.
- `flow.py` `join` (line 168) calls `conversations_join`, so the bot joins by itself. Nothing reacts to an invite event.
- `standin/app.py` `POST /alert` has no token and ignores any channel id. There is no join webhook.
- Preflight channels are routed by prefix `inc-preflight-` (`flow.py` line 165).

## Scope

- Add an `intake_rules` table (`org_id`, `id`, `pattern`, `channel_type` (`alert` | `change_event` | `general`), `action` (`investigate` | `none`), `auto_deploy` bool, `created_at`).
- Add a pure-function wildcard matcher: `*` matches any run of characters, `?` matches one character. Anchored to the whole name. It goes in a small module, for example `connector/app/rules.py`, and is used by `on_channel_created` and the invite path.
- Keep `INCIDENT_CHANNEL_PREFIX` as the default rule (`inc-*`, type `alert`) so existing behaviour is the same.
- Add an authenticated join webhook on `standin` (or the connector HTTP API on 8070): `POST /hooks/channel-join` with `channelId`, `channelType` (`incident`), and a bearer token. The token is generated once, shown once, and stored as a hash. Joining uses `conversations_join`.
- Add an invite handler: on Slack `member_joined_channel` for the bot user, match the channel name against the rules, then start an investigation (REQ-ENG-016, REQ-WF-044).
- Auto-deploy rule: a rule with `auto_deploy = true` joins and investigates a newly created channel that matches its pattern (REQ-ENG-018). Keep it separate from the manual rule table.
- Channel typing: only `alert` channels with the `investigate` action auto-investigate. `change_event` and `general` channels are joined but not investigated (REQ-WF-034).

## Acceptance criteria

- [ ] The wildcard matcher handles `*` and `?` and is anchored: `inc-*` matches `inc-0042-x`; `inc-?` matches `inc-7` but not `inc-42` (REQ-ENG-015, REQ-WF-044).
- [ ] A channel created with a name that matches an auto-deploy rule is joined and investigated (REQ-ENG-018).
- [ ] The join webhook joins a channel only with a valid bearer token and `channelType = incident`; anything else gets 401 or 400 (REQ-ENG-014, REQ-WF-043).
- [ ] The token is shown once at creation and is not retrievable afterwards (REQ-WF-043).
- [ ] When the bot is invited to a channel that matches a pattern, an investigation starts (REQ-ENG-016, REQ-WF-044).
- [ ] A `change_event` or `general` channel is joined but does not auto-investigate (REQ-WF-034).
- [ ] With no custom rules, the default `inc-*` alert rule gives the same behaviour as today (regression).

## Tests

- Unit tests in `tests/` (no network):
  - Matcher: `*`, `?`, anchoring, case behaviour (decide and document; default case-sensitive).
  - Webhook auth: missing token, wrong token, wrong `channelType`, and a valid join call with a fake Slack client.
  - Rule dispatch: alert, change event and general types, auto-deploy on and off.
- `tests/test_consistency.py`: no kind ids in `connector/` (CLAUDE.md rule).
- Existing `e2e/` tests keep the `inc-` path; do not edit them. New live checks go in a new unlocked script.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-014 | The system shall accept an incident-channel auto-join webhook carrying a channel ID, a channel type of incident, and a bearer token. | R |
| REQ-ENG-015 | The system shall match incident channel names against a wildcard pattern in which `*` matches any characters and `?` matches one character. | R |
| REQ-ENG-016 | The system shall start an investigation when the agent is invited to a channel whose name matches a configured pattern. | R |
| REQ-ENG-018 | The system shall join and investigate a newly created channel that matches an auto-deploy rule's naming pattern. | T |
| REQ-WF-034 | Alert channels connected to a team are typed Alert, Change event, or General; only Alert channels auto-investigate. | R |
| REQ-WF-043 | Resolve joins an incident channel when an incident tool posts channelId and channelType to an authenticated webhook, and the webhook token is shown once. | R |
| REQ-WF-044 | Resolve starts an investigation when it is invited to a channel whose name matches a configured wildcard pattern. | R |

## Notes

- Cross-epic: the webhook and the parsers for incident tools are alert-ingestion work (M05, INT E2). This ticket builds only the channel-join webhook and the rule table; M05 owns generic alert intake.
- Teams channels: REQ-ENG-014 and REQ-WF-043 mention the incident tool's channel. Only Slack is built here. Teams is M18.
- The current `channel_created` handler in `main.py` also calls `judge.on_channel_created`. Keep that call, or the judge button breaks.
- Locked test risk: the `inc-` naming is used by `e2e/` and `make incident`. Keep the default rule identical so locked tests keep passing.
- Question: Should a pattern without `*` or `?` match exactly, or as a prefix? The plan assumes exact. **Default (applies unless the owner objects):** exact.
- Soft link: M02-02 (the encrypted secret store for the join token reference); until then the join token is kept only as a hash, as in Scope.
