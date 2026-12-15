---
id: M18-01
title: Elasticsearch Cloud connection keys (read-only, user key)
epic: M18
priority: P1
status: todo
size: S
depends_on: [M02-03]
reqs: [REQ-INT-199, REQ-INT-200]
---

## Goal

Define the credential rules for the two Elasticsearch Cloud connection types: a Resolve-style read connection uses an encoded read-only API key with cluster monitor and index read privileges only, and a Traversal-style connection uses a user API key, never a cross-cluster key.

## Current state

- No Elasticsearch or OpenSearch integration exists in the repo (notes for both requirements). `connector/app/agent.py` and `connector/app/flow.py` read only Loki, Prometheus, Grafana and orders-sync.
- Credentials for connectors come from the M02 credential store, which does not exist yet.

## Scope

- Connection type `elasticsearch_cloud` in the M02 connector plugin interface (`config_schema`, `health()`). Config: cloud id or endpoint, and `credential` with `kind` (`encoded_read_key` or `user_key`).
- `encoded_read_key`: accept only the encoded form (base64 of `id:api_key`) and a role descriptor JSON that grants `monitor` cluster privilege and `read` index privilege on the allowed index patterns. Reject any descriptor with write, manage or cross-cluster privileges.
- `user_key`: accept a user API key; reject any key whose type or name marks it as cross-cluster.
- `health()` calls the cluster info endpoint with the key and reports the granted privileges with secrets removed.
- Secret handling: the key is stored only in the M02 credential store and never in `events.jsonl`; `messages.redact` removes it from error text.

## Acceptance criteria

- [ ] REQ-INT-199: an `encoded_read_key` with a descriptor holding monitor and index read passes validation.
- [ ] REQ-INT-199: a descriptor with any write, manage or cross-cluster privilege is rejected with the privilege named.
- [ ] REQ-INT-199: a key that is not in encoded form is rejected.
- [ ] REQ-INT-200: a `user_key` passes; a key marked cross-cluster is rejected (test on the key type field).
- [ ] No key value appears in validation errors, health output or the event log (test with a planted key).
- [ ] The connection stores `org_id`.

## Tests

- New unit tests `tests/test_elastic_keys.py`: descriptor validation, encoded-form check, cross-cluster rejection, redaction of key values. Fake health responses. No network.
- `make test` and `make lint` green.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-199 | A Resolve Elasticsearch Cloud connection shall use an encoded read-only API key with the role descriptor for cluster monitor and index read privileges. | R |
| REQ-INT-200 | A Traversal Elasticsearch Elastic Cloud connection shall use a user API key and not a cross-cluster key. | T |

## Notes

- Cross-epic: the Elasticsearch read tools and the Elastic/OpenSearch connector are M09 (INT E4 and E6). This ticket is the credential rule only.
- The epic file assigns these to M18; the owner should confirm (see the EPIC risks).
- Soft link: M09-07 (the Elasticsearch connector that uses this rule); until then the rule ships with its tests and no connector.
