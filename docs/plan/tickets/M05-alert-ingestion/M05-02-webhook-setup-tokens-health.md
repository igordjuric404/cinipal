---
id: M05-02
title: Webhook setup: token shown once, health check, auto-join webhook
epic: M05
priority: P1
status: done
size: M
depends_on: [M05-01]
reqs: [REQ-INT-122, REQ-INT-126, REQ-WEB-054]
---

## Goal

Let an admin create a webhook connection in the setup flow, see its endpoint and token exactly once, test the template with a sample payload, and create an incident channel through an auto-join webhook that takes a `channelId` and `channelType`.

## Current state

- `standin/app.py`: no token issuance, no health check, no setup UI. The only route is `POST /alert` (`standin/app.py` about line 340) and `GET /healthz`.
- Auto-join exists in a different form: `standin` opens the channel, and the connector joins it on `channel_created` (`connector/app/flow.py` `on_channel_created`, about line 153). There is no bearer-token webhook and no channel type.
- The Slack workspace must allow `channels:join`; today this is assumed, not checked.
- No web UI yet (M04). Incident Channels has no Create webhook action.

## Scope

- Admin API `POST /api/v1/alert-connections` (creates a connection, returns the token once) and `POST /api/v1/alert-connections/{id}/rotate-token` (returns a new token once; old token invalid). Token: 32 random bytes, base64url; only `token_hash` and an encrypted copy (M02 store) are kept. Admin role check is M04's; until then the API uses the API key from M11 or a local admin token in `.env`.
- Test endpoint `POST /api/v1/alert-connections/{id}/test` with a sample payload: runs the template, returns the normalised alert or the health-check error list (missing `id`, `time`, `action` or invalid JSON). Implements REQ-INT-122 (the health check).
- Auto-join webhook `POST /hooks/channels/{connection_id}`: JSON body `{"channelId": "...", "channelType": "public|private"}` with a bearer token; creates or joins the channel through the Slack adapter and records `channel_seen`. Returns 409 when the Slack app lacks `channels:join` (this is the REQ-INT-127 response, used here as the error path).
- Incident Channels page action `Create webhook` (WEB-054): a server endpoint returns endpoint URL and token once; the UI component is in M04.
- Token display rule: the value is returned in the creation response only; later reads return the prefix and creation date.

## Acceptance criteria

- [ ] Creating a connection returns a token once; a second read of the connection does not return the token.
- [ ] Rotating a token makes the old token fail with 401 on the alert webhook.
- [ ] The test endpoint with a payload lacking `time` returns the health-check error naming `time` (REQ-INT-122); invalid JSON returns a parse error.
- [ ] `POST /hooks/channels/{id}` with a valid bearer token and `channelId` joins the channel and records a `channel_seen` event; a bad token returns 401.
- [ ] When Slack returns a missing-scope error for `channels:join`, the endpoint returns 409 with a message naming the scope.
- [ ] The token never appears in logs or in `audit_events` (see M01-05).

## Tests

- Unit tests in `tests/`: token generation length and encoding, hash check, health-check error list for missing fields and invalid JSON, 409 mapping (fake Slack client).
- New unlocked `scripts/connection_setup_check.py`: create, test, rotate, auto-join against the running control service with a test Slack workspace (test workspace only).
- Locked e2e unchanged.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-122 | A Resolve Alert Webhook health check shall report a missing required field or invalid JSON from the template. | R |
| REQ-INT-126 | A Resolve incident channel auto-join webhook shall accept `channelId` and `channelType` in a JSON body with a bearer token shown once at creation. | R |
| REQ-WEB-054 | Resolve Incident Channels shall show a Create webhook action whose token is displayed once. | R |

## Notes

- REQ-INT-123 (setup shows endpoint and token, instructions completed before close) is not in this epic's list; it belongs to the M04 UI work. Mention in M04.
- REQ-INT-127 (409 on declined `channels:join`) is in the Notes as the error path only; its own requirement is not assigned here, so no change in coverage.
- Cross-epic: M04 (Incident Channels UI, admin role), M11 (API keys), M02 (credential store).
- Question: Should the auto-join webhook create a channel or only join an existing one? The requirement says "auto-join", this ticket assumes join only, with creation left to Slack. **Default (applies unless the owner objects):** join only; creation left to Slack.
