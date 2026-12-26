---
id: M02-09
title: Connection scope text and approver check
epic: M02
priority: P1
status: done
size: M
depends_on: [M02-03, M02-06]
reqs: [REQ-DEP-221, REQ-DEP-228]
---

## Goal

Store the exact scope or role each integration needs, and check that the Slack app asks for nothing beyond posting results. Approval rights are checked in the gate against the org approval rule, so an unapproved Slack user cannot approve.

## Current state

- Any non-bot Slack user in the workspace can click Approve (`CLAUDE.md`, Gotchas; `connector/app/flow.py` `on_click()`).
- Scopes live only in the Slack manifest `slack/cinipal.manifest.yaml` and the connector code. Not on any page.
- REQ-DEP-228 has not been checked against the manifest (gap in `docs/product/gaps/02-deployment-data-security-gaps.md`).

## Scope

- Column `connections.scope_text` (text, required on write-capable plugins): the exact scope or role the integration needs, written by the plugin (`config_schema` side) and shown on the page (M04).
- Check in the gate (M02-06 stage 4, replacing the stub): the approver must be a person (not a bot) who holds the org approval right (M04-07). Approval is org-level; there is no per-connection access list.
- Slack review: check every scope in `slack/cinipal.manifest.yaml` against "posting results only" and record the verdict per scope in this ticket's Notes section (no new file).

## Acceptance criteria

- [ ] A Slack user without the org approval right cannot approve; the click returns the refusal text and no fix runs (test with a fake Slack user).
- [ ] A user with the org approval right can approve; the approval is recorded with the approver id (test).
- [ ] A bot cannot approve (test).
- [ ] `GET /connections/{id}` returns `scope_text`; a connection without `scope_text` on a write-capable plugin fails validation (test).
- [ ] The Slack scope review is written down in the ticket notes with one line per manifest scope and a verdict (done or follow-up).

## Tests

- Unit, `tests/test_access.py` (new, pure): approval right checks and the bot refusal.
- Unit, `tests/test_flow_click.py` (new, fake Slack client): an unapproved click is refused.
- Live: the manifest review is manual, with the result in notes; no test against a real Slack workspace is required.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-221 | Traversal shall list the exact scope or role required on each integration page. | T |
| REQ-DEP-228 | Traversal Slack app shall have no write or data-plane access into connected systems beyond posting results. | T |

## Notes

- The page that shows `scope_text` is M04. This ticket stores and checks it.
- Waits on decision D8 ([DECISIONS.md](../../DECISIONS.md)): The Slack app must read the messages that mention the bot (for `@Cinipal`) and the alert channel events. Does that count as "data-plane access beyond posting results" under REQ-DEP-228? Proposal: read events needed for the mention flow are allowed and listed as an exception.
- Waits on decision D22 ([DECISIONS.md](../../DECISIONS.md)): Who holds the org approval right in the demo workspace? Proposal: the Slack user who runs `make up`, set by an env var.
- Cross-epic: M04 adds the UI for the scope text.
- Team level excluded (no enterprise features).

### Slack scope review (REQ-DEP-228)

Checked `slack/cinipal.manifest.yaml` against the Web API calls and event handlers in `connector/`. No scope
reaches a connected system. Reading what the mention and alert flows need is an exception to "posting results
only" (D8). The manifest is unchanged: removing scopes needs a reinstall by the workspace admin.

| Scope | Verdict | Why |
|---|---|---|
| `app_mentions:read` | done | read exception: the `@Cinipal` question |
| `channels:read` | done | read exception: finds `#incidents` and incident channel names |
| `channels:join` | done | joins a channel to post in it |
| `channels:history` | done | read exception: alert and incident channel messages |
| `channels:write.topic` | follow-up | only the stand-in app sets topics; remove |
| `groups:read` | follow-up | incident channels are public; keep only if private channels are supported |
| `groups:history` | follow-up | same as `groups:read`; remove with `message.groups` |
| `im:read` | follow-up | no DM feature; remove |
| `im:history` | follow-up | no DM feature; remove with `message.im` |
| `im:write` | follow-up | the bot opens no DM; remove |
| `mpim:read` | follow-up | no group DM feature; remove |
| `mpim:history` | follow-up | no group DM feature; remove |
| `chat:write` | done | posting results |
| `chat:write.public` | done | posting results; could go, the bot joins before it posts |
| `commands` | done | `/cinipal`; a request to the bot, reads no workspace data |
| `reactions:write` | follow-up | no call uses it; remove |
| `reactions:read` | follow-up | no handler for `reaction_added`; remove both |
| `pins:write` | done | pins the bot's own messages (status, judge button) |
| `pins:read` | done | finds those pins |
| `files:write` | follow-up | no file upload; remove |
| `files:read` | follow-up | no call reads files; remove |
| `links:read` | follow-up | no `link_shared` handler; remove |
| `links:write` | follow-up | no unfurls; remove |
| `users:read` | done | read exception: `users.info` refuses bots |
| `users:read.email` | done | read exception: matches a Slack user to a web app account |

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-230 | Traversal integration access shall be restricted per connection to selected users, groups and service accounts, with Workers and Chat accounts selected separately. | T |
