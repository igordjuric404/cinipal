---
id: M09-07
title: Elasticsearch and OpenSearch index allowlist
epic: M09
priority: P1
status: todo
size: S
depends_on: [M09-01, M09-15]
reqs: [REQ-INT-084]
---

## Goal

Add an Elasticsearch connector whose queries reach only the indices on its `indexAllowList`.

## Current state

- No Elasticsearch or OpenSearch connector. The reference lists OpenSearch as Satellite-only (`docs/product/spec/01-integrations.md`, A.1.1.1).
- The agent can query only Loki and Prometheus, through the helper scripts in `agent/bin/`.

## Scope

- Connector plugin `elasticsearch` (M02 interface), built on the official **`elasticsearch`** Python client (and `opensearch-py` for OpenSearch flavor, D25 — do not hand-roll HTTP, auth, or pagination). `connection` block: `url` (base URL), `secret_ref` (API key), `indexAllowList`
  (list of index names or patterns), `environment`. The same connector serves OpenSearch through a `flavor` field (proposal).
- Query tool: takes an index pattern. The tool server resolves it against `indexAllowList` and sends only the matched names
  to Elasticsearch. A request for `*`, `_all` or a pattern that matches nothing on the list is refused.
- Empty `indexAllowList`: every query is refused (default deny; matches "unknown = blocked" in M03). QUESTION below.

## Acceptance criteria

- [ ] A query on an index not matched by `indexAllowList` is refused and not sent (REQ-INT-084).
- [ ] A query on `*` or `_all` is refused even when the list is set (REQ-INT-084).
- [ ] The request sent to Elasticsearch names only indices that match the list (checked by a recorded-request test).
- [ ] With an empty list, every query is refused with a message that names the missing list.

## Tests

- Unit (`tests/test_elasticsearch_connector.py`, new file): allowlist matching table (exact name, glob, `*`, `_all`, unmatched);
  recorded request assertions. No network.
- `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-084 | A Resolve Elasticsearch connection shall limit queries to the indices matched by `indexAllowList`. | R |

## Notes

- Waits on decision D18 ([DECISIONS.md](../../DECISIONS.md)): Empty `indexAllowList`: refuse all queries (this ticket's default) or allow all? The spec does not say.
- Size S: one requirement. It could be merged with M09-06 under "search and error sources", but the one-connector rule keeps it separate.
- Cross-epic: none.
