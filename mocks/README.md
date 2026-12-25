# Vendor API Mocks & Local Stand-Ins (M09-15)

Run every third-party integration test locally without vendor accounts.

```bash
make mocks-up     # starts all 7 spec-driven vendor mocks + real local stand-ins (127.0.0.1 only)
make mocks-down   # stops and removes the mocks profile containers
```

## Pinned vendor specs

Every mock validates request bodies and responses against its pinned spec under `mocks/specs/<vendor>/`. Each folder includes a `SOURCE.md` recording the upstream spec URL and pin date (`2026-12-25`).

| Vendor | Port (`127.0.0.1`) | Spec file | Auth header | Default test credential |
|---|---|---|---|---|
| GitHub REST | `18081` | `mocks/specs/github/openapi.json` | `Authorization: Bearer <token>` (or `token <token>`) | `ghp_mock_cinipal_token` |
| PagerDuty REST v2 | `18082` | `mocks/specs/pagerduty/openapi.json` | `Authorization: Token token=<key>` | `pd_mock_cinipal_key` |
| Datadog v1/v2 | `18083` | `mocks/specs/datadog/openapi.json` | `DD-API-KEY` + `DD-APPLICATION-KEY` | `dd_mock_api_key` / `dd_mock_app_key` |
| Sentry REST | `18084` | `mocks/specs/sentry/openapi.json` | `Authorization: Bearer <token>` | `sntrys_mock_cinipal_token` |
| Opsgenie Alert v2 | `18085` | `mocks/specs/opsgenie/openapi.json` | `Authorization: GenieKey <key>` | `og_mock_cinipal_key` |
| incident.io v2 | `18086` | `mocks/specs/incidentio/openapi.json` | `Authorization: Bearer <token>` | `inc_mock_cinipal_token` |
| Linear GraphQL | `18087` | `mocks/specs/linear/schema.graphql` | `Authorization: <key>` (or `Bearer <key>`) | `lin_api_mock_cinipal` |

Every vendor mock exposes:
- `GET /__mock/health` — readiness probe.
- `POST /__mock/reset` — resets in-memory state back to the demo-world seed (`orders-sync`, `payment-webhook`).
- Rate-limit simulation: send `X-Mock-Rate-Limit: 1` to receive `429` with `Retry-After` and `X-RateLimit-Remaining: 0`.

## Real local open-source stand-ins

| Service | Image | Port (`127.0.0.1`) | Notes |
|---|---|---|---|
| Tempo | `grafana/tempo:2.6.1` | `13200` | Single-binary local trace store (`GET /ready`) |
| Mimir | `grafana/mimir:2.14.1` | `19009` | Single-binary Prometheus/Mimir store (`GET /ready`) |
| OpenSearch | `opensearchproject/opensearch:2.18.0` | `19200` | Single-node, security disabled for local tests |
| Elasticsearch | `docker.elastic.co/elasticsearch/elasticsearch:8.17.0` | `19201` | Single-node, xpack security disabled for local tests |
| LocalStack | `localstack/localstack:4.0.3` | `14566` | AWS CloudWatch, CloudWatch Logs, EC2, ECS, STS |
| Kubernetes (`kind`) | host cluster | kubeconfig | Run `kind create cluster --name cinipal-mock` on the host Docker daemon when testing M09-09/M09-10 |

## Guessed behaviour where the vendor spec is silent

The published OpenAPI / GraphQL specs omit several operational details. Where the spec is silent, the mocks use these deterministic behaviours (also noted in each vendor's `SOURCE.md`):

1. **GitHub:** `Link` pagination uses deterministic in-memory order; `429` + `Retry-After: 60` is triggered via `X-Mock-Rate-Limit: 1` (GitHub also uses `403` for primary rate-limit exhaustion).
2. **PagerDuty:** `From` header is optional on `PUT /incidents/{id}`; direct transition `triggered -> resolved` is permitted without an intermediate `acknowledged` step.
3. **Datadog:** `POST /api/v2/logs/events/search` performs case-insensitive substring matching on `filter.query` against service/message rather than full Datadog log query syntax; `meta.page.after` encodes integer offsets as strings.
4. **Sentry:** Cursor pagination uses `offset:limit:0` tokens in the `Link` header with `results="true"|"false"`.
5. **Opsgenie:** `POST /v2/alerts/{identifier}/acknowledge` and `/close` return HTTP `202` and apply immediately in memory (production Opsgenie processes them asynchronously); `{identifier}` matches either `id` or `alias`.
6. **incident.io:** `idempotency_key` deduplicates repeated `POST /v2/incidents` calls in memory; `after` paginates by incident ID in creation order.
7. **Linear:** The GraphQL endpoint implements the pinned `Query` (`issues`, `issue`, `teams`) and `Mutation` (`issueCreate`, `commentCreate`) fields using variable inputs rather than full GraphQL introspection/fragments; cursors use `cursor:<offset>`.
