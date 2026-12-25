---
id: M05-01
title: Generic alert webhook with bearer or token auth and a normalising template
epic: M05
priority: P0
status: todo
size: M
depends_on: [M01-02, M04-06, M02-03, M02-05, M17-07]
reqs: [REQ-INT-120, REQ-INT-121, REQ-API-067, REQ-API-068]
---

## Goal

Add a generic alert webhook per connection that checks an ingest token (bearer header or `token` query), renders the source payload with a template that must produce `id`, `time` and `action` (`fire`, `warn`, `resolve`), and stores one `Alert` row per alert.

## Current state

- `standin/app.py` `POST /alert` (about line 340): reads `body["alerts"]`, matches `fingerprint` against open incidents in `incidents.json`, opens a channel for `status == "firing"` and resolves on `"resolved"`. It accepts any request: no token check, no template, no `warn` action.
- `standin/app.py` `open_incident()` (about line 247): channel name `{PREFIX}{NNNN}-{alertname}`, counter in `counter.json`.
- The Grafana contact point is the only sender (`demo/grafana/alerting/`). No token is configured.
- No `alerts` table and no token storage. The encrypted credential store comes from M02.

## Scope

- Table `alert_connections(id, org_id, name, kind (generic | sentry | grafana | cloudwatch | poller), template jsonb, token_hash, token_ref, created_at, disabled_at)`. `token_ref` points to the M02 encrypted credential store; `token_hash` (sha256 with a per-row salt) is what the webhook checks.
- Table `alerts(id uuid, org_id, connection_id, source_id, fingerprint, action (fire | warn | resolve), alert_time timestamptz, labels jsonb, annotations jsonb, raw jsonb (redacted), created_at)`, unique on `(org_id, connection_id, fingerprint, action, alert_time)`. This replaces the `fingerprint` match on `incidents.json` for the new path.
- Route `POST /hooks/alerts/{connection_id}` in `control/ingest/alerts.py`, mounted in the control plane. Associate the normalized alert with its M01 investigation ID before submitting a job. The Grafana demo uses M02 connections, M04 Slack identity and M17 egress controls.
- Auth: `Authorization: Bearer <token>` or `?token=<token>`; compare with `hmac.compare_digest` against `token_hash`; 401 on mismatch, no body detail.
- Template: a JSON object per connection mapping `id`, `time`, `action` to JSON paths in the payload, plus an `action_map` (for example `firing -> fire`, `resolved -> resolve`, and a severity rule for `warn`). The Grafana payload gets a built-in template so the existing demo keeps working.
- Rendering rejects output without `id`, `time` (ISO 8601 parse) or `action` in the allowed set, with HTTP 422 and the missing field names (REQ-API-068).
- The `standin` `POST /alert` stays for the demo path, and calls the new ingest with its Grafana template until M05-05 moves Grafana to the connection model.
- Access log must not record the `token` query value (M01-05 redaction rule).

## Acceptance criteria

- [ ] A request with `Authorization: Bearer <token>` for a valid connection is accepted (200) and stores one `alerts` row per alert.
- [ ] The same request with `?token=<token>` is accepted; with a wrong or missing token it returns 401 and stores nothing.
- [ ] A template with a `warn` rule renders `action = warn` for a matching alert.
- [ ] A payload whose template output lacks `id`, `time` or `action` returns 422 and names the missing field (REQ-API-068).
- [ ] A repeated delivery of the same alert (same fingerprint, action and time) stores no second row.
- [ ] The access log line for a request with `?token=` shows `token=[redacted]`.
- [ ] The Grafana demo path still opens a channel for a fault (locked e2e happy path).

## Tests

- Unit tests in `tests/`: token check (bearer, query, wrong, missing), template rendering (all three actions, missing fields), dedupe key, redaction in the log formatter. No network.
- New unlocked `scripts/alert_webhook_check.py` against the running `control` service: bearer and query, 401, 422, duplicate delivery.
- Locked e2e unchanged.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-120 | A Resolve generic Alert Webhook shall accept the ingest token as `Authorization: Bearer <token>` or as a `token` query parameter. | R |
| REQ-INT-121 | A Resolve Alert Webhook template shall produce JSON with required fields `id`, `time` (ISO 8601) and `action` (`fire`, `warn` or `resolve`). | R |
| REQ-API-067 | Resolve Alert Webhook shall accept POST with a bearer header or `token` query parameter and render a template into an alert event with `id`, `time` and `action` (`fire`, `warn` or `resolve`). | R |
| REQ-API-068 | Resolve Alert Webhook shall reject a template output that lacks `id`, `time` or `action`. | R |

## Notes

- Blueprint: connectors are plugins with `webhook_parsers()`. The Grafana and generic templates here are config data, to be moved behind the M02 plugin interface later.
- Cross-epic: M02 (credential store for `token_ref`), M01 (Postgres tables), M06 (redaction of stored `raw`), M08 (alert model consumed by triage).
- Question: Should `raw` be stored at all? It may carry secrets from labels; this ticket stores it after redaction only. **Default (applies unless the owner objects):** store only after redaction.
- Waits on decision D3 ([DECISIONS.md](../../DECISIONS.md)): Confirm the `control/` package name and that FastAPI is the first control-plane service (blueprint section 4).
