---
id: M17-09
title: Declarative integrations file
epic: M17
priority: P1
status: dropped
size: S
depends_on: [M02-03]
reqs: []
---

## Goal

Declare each integration in one file, `integrations.yaml`, validated against a JSON schema when the gateway starts, with secrets referenced by name and never written inline.

## Current state

- Configuration is environment variables today: `ORDERS_SYNC_URL`, `LOKI_URL`, `PROM_URL`, `GRAFANA_URL`, `GRAFANA_PUBLIC_URL`, Slack tokens, `INCIDENT_CHANNEL_PREFIX` (`connector/app/flow.py`, `connector/app/agent.py`, `connector/app/messages.py`, `standin/app.py`). No integrations file exists.
- The compose files pass these values through `environment:` blocks.

## Scope

- File `gateway/integrations.yaml` (example in `gateway/integrations.example.yaml`). Each entry: `key`, `type` (for example `grafana`, `loki`, `prometheus`), `create` (the connection creation flag or method), `secretName` or `secret` (exactly one), and `connection` (URL or host, and options).
- JSON schema `gateway/integrations.schema.json`. The gateway validates at start and refuses to run on a schema error, with a message naming the entry.
- Secrets: `secretName` refers to the M02 credential store; `secret` (inline) is accepted only in the dev profile and is rejected in the strict profile (M17-02).
- Migration: current env values map to entries in the example file; the env path still works and is marked deprecated.

## Acceptance criteria

- [ ] REQ-INT-010: an entry with `type`, `create`, one secret field and `connection` validates.
- [ ] REQ-INT-010: an entry missing `type`, or with both `secret` and `secretName`, fails validation with the entry key in the message.
- [ ] Inline `secret` values are rejected in the strict profile (test).
- [ ] The example file validates in `make test`.
- [ ] Secret values never appear in the validation error or the gateway log (test with a planted secret).

## Tests

- New unit tests `tests/test_integrations_file.py`: valid and invalid samples, strict-profile rejection, error text has no secret. No network.
- `make test` and `make lint` green.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.

- The top-level key is `integrations:` as the spec says.
- Depends on the M02 config_schema interface; the schema here is the file-level schema, and each connector's `config_schema` is checked inside it.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-010 | Each Satellite integration shall be declared under `integrations:` with `type`, `create`, `secretName` or `secret`, and `connection`. | R |
