---
id: M09
title: Core integrations
phase: 2
priority: P0
status: todo
depends_on: [M02, M03]
---

## Goal

Connect the observability, cloud, Kubernetes and code sources that the core investigation path needs, each as a
connector plugin of the M02 framework, with read-only defaults and the write gates that M03 enforces. Write
actions stay behind the action executor and approval; no connector runs a write inside an agent turn.

## Why

Gap areas (see `docs/product/gap-blueprint.md` section 3, M9): INT E4 observability data sources, INT E5 cloud,
Kubernetes and write guards, INT E6 code hosts and CI/CD, INT E9 MCP and API surfaces, GOV E11 integration-specific
write gates, and KNW E6 external sources and integrations. Source maps: `docs/product/gaps/01-integrations-gaps.md`,
`docs/product/gaps/05-knowledge-learning-gaps.md`, `docs/product/gaps/07-governance-identity-gaps.md`.

Today Cinipal reads only the local stack (Loki, Prometheus, Grafana) with the lgtm admin password and no tenant
header, keeps every secret in `.env`, and seeds the knowledge base from the repo `kb/` at each connector start.

## Child tickets

| id | title | priority | size | depends_on | req count | build order |
|---|---|---|---|---|---|---|
| M09-01 | Connection registry, secrets and environment scoping | P0 | M | M01-01, M02-02, M02-03 | 4 | 1 |
| M09-02 | Grafana, Loki and Mimir connection | P1 | M | M09-01, M09-15 | 3 | 2 |
| M09-03 | Knowledge source sync engine | P1 | M | M09-01 | 7 | 3 |
| M09-04 | GitHub read-only connector and directory import | P1 | M | M09-01, M09-03, M03-01, M09-15 | 11 | 4 |
| M09-05 | Datadog connection | P1 | S | M09-01, M09-15 | 3 | 5 |
| M09-06 | Sentry read-only connection | P1 | S | M09-01, M09-15 | 2 | 6 |
| M09-07 | Elasticsearch and OpenSearch index allowlist | P1 | S | M09-01, M09-15 | 1 | 7 |
| M09-08 | Generic MCP client and write classification | P1 | M | M02-12, M03-01, M02-14 | 2 | 8 |
| M09-09 | Kubernetes connection, RBAC and namespaces | P1 | M | M09-01, M02-03, M02-05, M09-15 | 7 | 9 |
| M09-10 | Kubernetes read-only verb allowlist | P1 | S | M09-09 | 3 | 10 |
| M09-11 | AWS read connection (cross-account role) | P1 | M | M09-01, M09-15 | 4 | 11 |
| M09-12 | CloudWatch queries with region and log group limits | P1 | S | M09-11 | 2 | 12 |
| M09-13 | AWS write and destructive gates | P1 | M | M09-11, M03-08 | 4 | 13 |
| M09-14 | Connector egress and sizing rules (dropped) | P1 | S | M09-01 | 0 | 14 |

Total: 53 requirements (1 P0, 52 P1), each in exactly one child ticket.

## Exit criteria

- [ ] Every connection type above is created from the UI or API with its required fields, and refused without them.
- [ ] Integration tokens are read from the secret store, not `.env`, and rotate without a stack restart.
- [ ] Every read path enforces its allowlist (indices, log groups, namespaces, repositories, regions) before the query is sent.
- [ ] No connector in this epic registers a write tool, except the AWS write classes, which run only through the action executor after approval.
- [ ] `make test` and `make lint` pass; the locked tests (`e2e/LOCK.sha256`) are unchanged.

## Out of scope

- P2 and P3 work on these sources: New Relic and Splunk, Azure, GCP, dashboards beyond Grafana, Kubernetes writes
  (restart, scale, undo) beyond the approval flow of M03/M16, GitHub PR creation (M16), Confluence and Atlassian (M18).
- PagerDuty and Opsgenie paging adapters (M08). The PagerDuty egress rule was in M09-14, which is dropped with the BYOC scope.
- Enterprise features (owner decision 2026-12-15): team-scoped GitHub import (the team part of REQ-KNW-022), BYOC egress and sizing rules (M09-14, REQ-DEP-140, REQ-KNW-185).
- Gateway enforcement and egress allowlists (M17), enterprise identity for connection access (M19).

## Risks and open questions

- Question: The `delivers` line in the epic input lists Kubernetes "restart/scale/undo", but the P0/P1 requirements **Default (applies unless the owner objects):** read-only in M09; write verbs move to a later epic.
  (REQ-INT-073, REQ-GOV-038, REQ-DEP-213) make the Kubernetes integration read-only. This epic builds read only.
  Confirm that writes wait for M03/M16.
- Question: The `disableWrites` flag (REQ-INT-053) is referenced by REQ-INT-054 and REQ-INT-055 but is not in this **Default (applies unless the owner objects):** M09-01 adds `disable_writes` with default true.
  epic's items. Confirm which epic owns it (M02 or M03). M09-01 adds the column so both can use it.
- Waits on decision D19 ([DECISIONS.md](../../DECISIONS.md)): The secret store for REQ-KNW-186 is not chosen (M02 encrypted store, AWS Secrets Manager, or Vault, which
  REQ-DEP-081 implies). See M09-01.
