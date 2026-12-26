---
id: M09-06
title: Sentry read-only connection
epic: M09
priority: P1
status: done
size: S
depends_on: [M09-01, M09-15]
reqs: [REQ-INT-192, REQ-INT-193]
---

## Goal

Add a Sentry connector that uses an API token with only the read scopes, and never uses the DSN for reads.

## Current state

- No Sentry connector. Nothing in the repo reads Sentry data.
- Sentry is cloud-only in the reference (`docs/product/spec/01-integrations.md`, A.1.1.1).

## Scope

- Connector plugin `sentry` (M02 interface). `connection` block: `org`, `secret_ref` for an API token, `environment`.
  No DSN field in `config_schema`: the DSN is an ingest key and is not stored by this connector (REQ-INT-193).
- Token scope check at connect: the token must have read scopes for event, project, releases, org, member, team and alerts
  (REQ-INT-192). Write scopes on the token are refused at connect (the token must not carry `:write` or `:admin` for these areas).
- Read tools: issues and events, projects, releases, organisation members and teams, alert rules. Each tool name maps to one listed area.

## Acceptance criteria

- [ ] A token without one of the seven read areas is refused at connect (REQ-INT-192).
- [ ] A token with any write or admin scope on those areas is refused at connect (REQ-INT-192).
- [ ] The connector config has no DSN field, and no read call uses a DSN (REQ-INT-193).
- [ ] Each read tool is tagged with the one scope area it uses; a test lists tools and checks every area is in the allowed list.

## Tests

- Unit (`tests/test_sentry_connector.py`, new file): scope check against fake token scope lists; config schema has no DSN; tool-to-area tags.
- No network. `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-192 | A Traversal Sentry connection shall use only read scopes: event, project, releases, org, member, team and alerts. | R,T |
| REQ-INT-193 | A Traversal Sentry connection shall not use the DSN for reads. | T |

## Notes

- Question: Does Sentry's API expose the scope list the way the check needs (token scopes, or the auth-token scopes endpoint)? Confirm before the check is written. **Default (applies unless the owner objects):** use the endpoint Sentry exposes; confirm against its API before the check is written.
- Question: Is a DSN needed for anything in Cinipal (for example, to mark an alert as sent)? If not, the connector never holds one. **Default (applies unless the owner objects):** no; the connector never holds a DSN.
- Cross-epic: Sentry alert webhooks are M05 (alert ingestion).
