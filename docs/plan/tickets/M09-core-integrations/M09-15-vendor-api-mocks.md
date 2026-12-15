---
id: M09-15
title: Vendor API mocks built from official API specs
epic: M09
priority: P1
status: todo
size: M
depends_on: [M02-03]
reqs: []
---

## Goal

Test every integration without vendor accounts: a mock service per vendor whose routes, fields, auth checks,
errors and pagination follow the vendor's published API spec, plus real local stand-ins where an open-source
version exists.

## Current state

- No vendor accounts exist (Datadog, PagerDuty, Opsgenie, incident.io, Sentry, AWS, GitHub App, Linear, Notion).
- Local today: Grafana, Loki, Prometheus (otel-lgtm). The stand-in fakes incident.io channel creation only.

## Scope

- New `mocks/` service group (`mocks/compose.yml`, profile `mocks`, ports on 127.0.0.1): one small FastAPI app
  per vendor, generated from the vendor's official OpenAPI file where one is published (GitHub REST, PagerDuty
  REST v2, Datadog v1/v2, Sentry, Opsgenie, incident.io v2; Linear is GraphQL: use its published schema). Store
  the spec files under `mocks/specs/<vendor>/` with their source URL and date.
- Each mock: validates auth headers the way the vendor does (401/403 bodies as documented), validates request
  bodies against the spec, returns responses that validate against the spec's response schemas, supports the
  documented pagination and rate-limit headers (429 with `Retry-After`), and serves scenario data that matches
  the demo world (same services, times, ids as the injected fault).
- Write calls (ack, resolve, PR, comment) change mock state and are visible to later reads, so approval → action
  → verify can be tested end to end.
- Real local stand-ins instead of mocks: Tempo and Mimir (Grafana images), OpenSearch and Elasticsearch
  containers, kind for Kubernetes, LocalStack for the AWS calls used (CloudWatch, EC2/ECS describe, STS).
- Contract test per mock: every route used by a connector is in the spec; every mock response validates.
- `make mocks-up` / `make mocks-down`.

## Acceptance criteria

- [ ] Each vendor connector in M09 and M08 has its tests running against its mock or local stand-in.
- [ ] Every mock response used by a connector validates against the vendor spec (contract test in `tests/`).
- [ ] Mocks enforce auth and return the documented error shapes for bad or missing credentials.
- [ ] A write through a mock (for example PagerDuty resolve) is visible to the next read.
- [ ] Spec files are pinned with source and date; a doc page lists which behaviour is guessed where the spec is silent.

## Tests

- Contract tests (fast, no network): spec validation of mock responses.
- Connector tests against `make mocks-up`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| — | Owner request 2026-12-15: mock third-party services from their docs instead of real accounts. | — |

## Notes

- Mocks cannot show undocumented behaviour (real rate limits, eventual consistency, odd edge cases). A real
  account test per vendor stays a later step.
