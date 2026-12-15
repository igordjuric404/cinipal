---
id: M02-03
title: Connection model, save-verify-rollback and health status
epic: M02
priority: P0
status: todo
size: M
depends_on: [M02-01, M02-02, M01-01]
reqs: [REQ-INT-001, REQ-INT-002, REQ-INT-004, REQ-DEP-073]
---

## Goal

Add the connection: a named, optionally environment-scoped binding of one connector plugin to credentials. A connection is saved first, then verified by its plugin's `health()`. If verification fails the previous credentials come back, and only an admin-configured destination can be used.

## Current state

- No connection model. Config is `.env` only: `LOKI_URL`, `PROM_URL`, `GRAFANA_URL`, `ORDERS_SYNC_URL` in `connector/compose.yml` (environment block).
- `connector/app/main.py` has `/healthz` for the connector process only.
- Destinations are fixed in code and env: `ORDERS_SYNC_URL`, `LOKI_URL`, the table `FIX_ACTIONS` in `connector/app/messages.py`.
- `make preflight` checks Slack tokens only (`Makefile`).

## Scope

- Postgres tables:
  - `connections`: `id`, `org_id`, `name` (unique per org), `plugin` (plugin id, for example `loki`, `prometheus`, `orders-sync`), `environments` (text array; empty means all), `config` (jsonb, validated against the plugin's `config_schema`), `status` (`unverified` | `healthy` | `unhealthy` | `credentials_revoked`), `write_enabled` (bool, default false; used by M02-06), `created_at`, `updated_at`.
  - `destinations`: `id`, `org_id`, `connection_id`, `host`, `port`, `scheme`, `approved_by`, `approved_at`. A connection may call only hosts listed here (REQ-DEP-073).
- Plugin interface (new `connectors/base.py`): `config_schema` (JSON Schema), `health(config, secrets) -> HealthResult`, `tools() -> list[ToolDef]`, `webhook_parsers() -> dict`. The interface is defined here; the first plugin is `orders-sync` and the Loki/Prometheus helpers are wrapped later in M09. Mention: `tools()` is only a declaration here; calls go through M02-05.
- Save flow, in this order (REQ-INT-001, REQ-INT-004):
  1. Validate `name`, `environments`, `config` against the schema; save the connection row (`status = unverified`) and the new secret version as `active`, previous as `previous`.
  2. Run `health()` with the new credentials.
  3. Success: `status = healthy`, `last_health_at` set.
  4. Failure: `rollback(connection, purpose)` re-activates the previous version (or, if none, leaves `unverified` and no secret); the error text is redacted; the save returns the failure.
- Health check result is stored: `connection_health(id, connection_id, checked_at, ok, detail_redacted, latency_ms)`. The Integrations page that lists every status is M04; this ticket provides `GET /connections` with `status` and `last_health` for each row (REQ-INT-002 back-end half).
- Destination rule (REQ-DEP-073): an outbound call whose host is not in `destinations` for that connection is refused by the tool server (wired in M02-05); saving a destination needs an admin.

## Acceptance criteria

- [ ] `POST /connections` with a valid name and credentials stores the row before `health()` is called (test: `health()` sees the row in the DB).
- [ ] A `health()` failure on save restores the previous secret version; the old credential still works afterwards (test with a fake plugin).
- [ ] With no previous version, a failed save leaves no active secret.
- [ ] `environments` blank means all environments; a non-empty list is stored as given.
- [ ] A connection whose `config` fails the plugin schema is rejected before any row is written.
- [ ] A call to a host not in `destinations` is refused (unit test on the destination check).
- [ ] `GET /connections` returns each connection with `status` and `last_health_at`; no secret value is in the response.
- [ ] `write_enabled` defaults to false for a new connection.

## Tests

- Unit, `tests/test_connections.py` (new, fake plugin, in-memory store): save order, rollback, schema validation, destination check.
- Unit: a JSON Schema check of the `orders-sync` `config_schema`.
- Live (new, unlocked): `scripts/connection_check.py`, run with `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/connection_check.py`; creates a test connection against the demo `orders-sync` and checks the health result. Synthetic data only.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-001 | Connection takes name, optional environments and credentials; saved before health check. | R |
| REQ-INT-002 | Health result after save; Integrations page shows every connection status. | R |
| REQ-INT-004 | Credentials verified on save; failed credentials rolled back. | T |
| REQ-DEP-073 | Destination allowed only when an admin has configured it. | T |

## Notes

- The Integrations page is M04 (UI). The test query and the health badge are M02-10.
- Question: Should a connection with `status = unverified` be usable by the agent? Proposed: no, `unverified` and `unhealthy` connections are not offered as tools. **Default (applies unless the owner objects):** no, as proposed.
- Cross-epic: REQ-INT-002 has a UI half in M04. M09 writes the real plugins.
- Seed: the demo `orders-sync` connection is created at start by the connector, with `write_enabled = true` and the destination `ORDERS_SYNC_URL`. See M02-06.
- Team level excluded (no enterprise features).
