---
id: M09-01
title: Connection registry, secrets and environment scoping
epic: M09
priority: P0
status: todo
size: M
depends_on: [M01-01, M02-02, M02-03]
reqs: [REQ-KNW-186, REQ-KNW-175, REQ-KNW-024, REQ-INT-096]
---

## Goal

Give every external connection one registry row (type, create flag, secret reference, connection block, environment),
with the secret values held in the credential store so that rotating a token needs no `.env` edit and no restart.
Refuse knowledge sources whose connection does not exist, and refuse joins across environments.

## Current state

- Integration tokens live in `.env` (`.env.example`). `deploy/deploy.sh` line 57 copies `.env` to the VM. Rotation means
  edit and restart.
- Integrations are environment variables: `LOKI_URL`, `PROM_URL`, `GRAFANA_URL` in `.env.example` and `connector/app/agent.py`
  lines 19 to 21. There is no integration registry and no connection table.
- Single environment only. Alerts and logs carry no environment name, so nothing checks a join.
- `connector/app/messages.py` line 34 (`_SECRET_KEYS`) and `redact()` keep the Slack tokens out of Slack text. Nothing
  covers integration tokens yet.
- The encrypted credential store is M02; Postgres with `org_id` on rows is M01. Neither is built yet in this repo.

## Scope

- Postgres table `integration_connections` (M01 migrations): `id`, `org_id`, `type` (enum: grafana, loki, mimir, prometheus,
  datadog, elasticsearch, sentry, kubernetes, aws, github, mcp), `create_flag` (bool), `secret_ref` (name of a secret
  in the M02 credential store, never the value), `connection` (jsonb: the connection block for that type),
  `environment` (text, not null), `disable_writes` (bool, default true), `status` (connected, failed, unknown),
  `created_at`, `updated_at`. Every query filters on `org_id`.
- Secret handling: the connector and tool server read values by `secret_ref` at call time. Each secret has a
  `secret_version`; a rotate operation replaces the value and bumps the version, and the next tool call uses it. Values
  are never returned by an API, written to a log or the audit trail, or shown in Slack. The old value is not kept
  readable after rotation.
- `.env` keeps only bootstrap values (Slack tokens, model token, deployment settings). Integration token variables are
  marked deprecated in `.env.example`.
- Source gate (REQ-KNW-024): the knowledge-source create path in M09-03 calls one function,
  `require_connected(type, org_id)`, which returns a refusal naming the missing connection unless its status is `connected`.
- Environment (REQ-INT-096): `environment` is required on every connection and copied onto every alert row (M05 alert model).
  The tool server's join helper compares environment names and returns an error, with no data, when they differ.

## Acceptance criteria

- [ ] A connection row can be created with type, create flag, secret reference, connection block and environment; an unknown type or a missing environment is refused.
- [ ] Integration token values are read from the credential store by `secret_ref`; `.env.example` marks integration token variables deprecated.
- [ ] Rotating a secret changes the value used by the next tool call, with no container restart (REQ-KNW-186).
- [ ] A test with a fake token confirms the value does not appear in logs, API output, audit payloads or Slack text (REQ-KNW-186).
- [ ] Adding an external knowledge source whose connection is not `connected` is refused with an error that names the connection (REQ-KNW-024).
- [ ] The connection block for each type follows one shape: `type`, `create`, `secretName`, `connection` (REQ-KNW-175).
- [ ] Joining an alert with logs or dashboards whose environment name differs returns an error and no rows (REQ-INT-096).
- [ ] Every connection and alert row has a non-empty `environment` and an `org_id`.

## Tests

- Unit (`tests/test_integration_registry.py`, new file): schema validation for each type, refusal of missing fields,
  secret redaction with a fake token, rotation bumps the version, `require_connected` refusal, environment join guard.
  No network.
- No locked test changes. `make test` and `make lint` must pass.
- Live check (optional, unlocked): a script in `scripts/` (not `e2e/`) that creates a connection with a synthetic secret
  and rotates it. Run with `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/<x>.py`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-186 | Store integration tokens in a secret manager so that they can be rotated without changing Helm charts. | R |
| REQ-KNW-175 | Define each Satellite integration with a `type`, a `create` flag, a `secretName` for a Kubernetes secret, and a `connection` block. | R |
| REQ-KNW-024 | Refuse to add an external source until its underlying integration is connected. | R |
| REQ-INT-096 | Resolve shall group data by environment and shall not link alerts, logs and dashboards whose environment names differ. | R |

## Notes

- P0 ticket. Its `connection` block shape is reused by every later ticket in M09.
- Waits on decision D19 ([DECISIONS.md](../../DECISIONS.md)): Which secret manager does REQ-KNW-186 mean? Options: the M02 encrypted store (default in this plan), AWS
  Secrets Manager, or Vault (REQ-DEP-081 refers to "the vault"). Decide before the secret reader is built.
- Question: Owner of the `disableWrites` flag (REQ-INT-053, not in M09). This ticket adds `disable_writes` (default true) **Default (applies unless the owner objects):** as above.
  so that M09-04 and M09-13 can use it. Confirm that the default matches REQ-INT-055.
- Cross-epic: M02 (credential store, connector interface), M01 (Postgres, `org_id`), M05 (alert model gets `environment`).
- REQ-INT-096 was assigned to E4 in the gap map; it is implemented here because the registry owns environment.
