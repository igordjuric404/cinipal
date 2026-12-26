---
id: M09-15
title: Vendor API mocks built from official API specs
epic: M09
priority: P1
status: done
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

- New `mocks/` service group (`mocks/compose.yml`, profile `mocks`, ports on 127.0.0.1) using **Prism** (OpenAPI mock server) or **WireMock** driven by each vendor's pinned OpenAPI spec (D25 — instead of building a fleet of custom stateful FastAPI vendor mocks; use WireMock stateful scenarios where write-then-read state is needed, and a schema-driven mock for Linear's GraphQL schema). Store
  the spec files (GitHub REST, PagerDuty REST v2, Datadog v1/v2, Sentry, Opsgenie, incident.io v2, Linear GraphQL) under `mocks/specs/<vendor>/` with their source URL and date.
- Each mock: validates auth headers the way the vendor does (401/403 bodies as documented), validates request
  bodies against the spec, returns responses that validate against the spec's response schemas, supports the
  documented pagination and rate-limit headers (429 with `Retry-After`), and serves scenario data that matches
  the demo world (same services, times, ids as the injected fault).
- Write calls (ack, resolve, PR, comment) change mock state and are visible to later reads. Exercise this with
  direct HTTP requests so no adapter or approval flow is needed to verify the mock.
- Real local stand-ins instead of mocks: Tempo and Mimir (Grafana images), OpenSearch and Elasticsearch
  containers, kind for Kubernetes, LocalStack for the AWS calls used (CloudWatch, EC2/ECS describe, STS).
- Contract test per mock: every implemented route and response conforms to the pinned spec. Use direct HTTP
  smoke checks for the local stand-ins.
- `make mocks-up` / `make mocks-down`.

## Acceptance criteria

- [ ] The mock suite passes with no application adapters installed. Direct HTTP tests exercise the mock
  routes and the supported endpoints on the local stand-ins.
- [ ] Every implemented mock route and its responses validate against the pinned vendor spec.
- [ ] Mocks enforce auth and return the documented error shapes for bad or missing credentials.
- [ ] A write through a mock (for example PagerDuty resolve) is visible to the next read.
- [ ] Spec files are pinned with source and date; a doc page lists which behaviour is guessed where the spec is silent.

## Tests

- Contract tests (fast, no network): spec validation of mock responses.
- Direct HTTP self-tests against `make mocks-up`: success, auth failures, pagination, rate limits and
  write-then-read where supported. Downstream M08 and M09 adapter tickets own their tests against the mocks
  or stand-ins; those tests are not prerequisites for completing M09-15.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| — | Owner request 2026-12-15: mock third-party services from their docs instead of real accounts. | — |

## Notes

- Mocks cannot show undocumented behaviour (real rate limits, eventual consistency, odd edge cases). A real
  account test per vendor stays a later step.
