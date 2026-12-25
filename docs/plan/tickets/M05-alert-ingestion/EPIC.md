---
id: M05
title: Alert ingestion and triggers
phase: 1
priority: P0
status: todo
depends_on: [M01, M02]
---

## Goal

Turn every alert source into one `Alert` model that is received through a signed, token-checked webhook per connection, normalised by a template that must produce `id`, `time` and `action` (`fire`, `warn`, `resolve`), filtered by per-alert-type rules, and answered in the alert channel with a triage thread, a verdict and reuse of earlier findings.

## Why

Gap areas: INT E2 (Alert ingestion and triggers: generic webhook, normalised alerts, filters, on-demand investigation), UI E4 and API E4 (alert ingestion, triage and verdicts), SLK E4, WF E3 (intake), ENG E3 (intake). Today `standin/app.py` `POST /alert` accepts any request, reads only the fixed Grafana payload (`alerts[].status`, `fingerprint`), and opens a channel for every firing alert (`open_incident`). Only prefix channels are watched (`connector/app/flow.py` `on_channel_created`). See `docs/product/gaps/01-integrations-gaps.md` (E2), `docs/product/gaps/06-interfaces-apis-gaps.md` (E4).

## Child tickets

| id | title | priority | size | depends_on | req count | build order |
|---|---|---|---|---|---|---|
| M05-01 | Generic alert webhook with bearer or token auth and a normalising template | P0 | M | [M01-02, M04-06, M02-03, M02-05, M17-07] | 4 | 1 |
| M05-02 | Webhook setup: token shown once, health check, auto-join webhook | P1 | M | [M05-01] | 3 | 2 |
| M05-03 | Alert filters, wildcard channel match and on-demand investigation | P1 | M | [M05-01, M05-02] | 3 | 3 |
| M05-04 | Triage thread, verdicts and reuse of earlier findings | P1 | M | [M05-03] | 3 | 4 |
| M05-05 | Additional alert sources: Sentry, pulled alerts, CloudWatch | P1 | M | [M05-01, M01-02, M02-03, M09-02, M09-06, M09-12] | 3 | 5 |

Total: 16 requirements (P0: 2, P1: 14, counting the API duplicates REQ-API-067 and 068 and the Slack and web items).

## Exit criteria

- [ ] `POST /hooks/alerts/{connection_id}` accepts the token as `Authorization: Bearer` or `?token=` and returns 401 otherwise.
- [ ] Each alert is stored as one `Alert` row (`id`, `time`, `action`, labels, annotations) with the source fingerprint deduplicated per connection.
- [ ] A template output without `id`, `time` or `action` is rejected with 422 and the health check reports the missing field.
- [ ] Tokens are shown once at creation and stored hashed; a lost token is replaced, not revealed.
- [ ] Alert filters decide auto-investigation; an alert matching no filter can be investigated with `@Cinipal /rca` (the spec's `@Resolve /rca`).
- [ ] Every alert in a watched channel gets a verdict (`Address Now`, `Address Soon`, `Alert Needs Update`), impact and fixes, and a repeat root cause points at the earlier finding.
- [ ] Sentry, a pulled alert source and CloudWatch (with AWS connected) each produce the same `Alert` rows.
- [ ] Locked e2e suite stays green, including the Grafana path through `standin` (`e2e/` is not edited).

## Out of scope

- Connector webhook parsers for Alertmanager, Datadog, PagerDuty and the generic JSON format as connector plugins (REQ-DEP and M02 `webhook_parsers()`); this epic uses the generic template only.
- Alert filter value `Handle` and paging routing (Primary On-Call, REQ-INT-133, 134): M08.
- Triage digest, escalation criteria versions and humans-take-precedence rules: M08.
- Splunk, Dynatrace, Datadog and other pulled sources beyond the poller job (REQ-INT-124, 128): M09 and M18.
- Microsoft Teams alert channels (REQ-TMS): M18.

## Risks and open questions

- Question: What does the `warn` action do in the pipeline? Open a channel, post only, or record without a channel? This epic assumes: record and post in the alert channel, no auto-investigation unless a filter says so. **Default (applies unless the owner objects):** record it and post to the alert channel; no investigation unless a filter says so.
- Question: Token lifetime and rotation for the generic webhook: none, or rotate per connection on demand? **Default (applies unless the owner objects):** a per-connection token, rotated on demand, no automatic expiry.
- Overlap with M08 (alert filters Off / Investigate / Handle) and M07 (verdict schema, parallel sub-agents). Ticket M05-03 and M05-04 must land the schema change once, with M07.
- The demo Grafana contact point (`demo/grafana/alerting/`) must send the token once tokens are required; a Grafana restart is needed after the change (`docker compose restart lgtm`). The locked e2e uses the current payload, so the token check must not break it until the demo is re-pointed.
