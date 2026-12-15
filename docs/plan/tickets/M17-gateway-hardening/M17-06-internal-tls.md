---
id: M17-06
title: Internal TLS between services (single-tenant)
epic: M17
priority: P1
status: dropped
size: M
depends_on: [M17-02]
reqs: []
---

## Goal

Encrypt traffic between the web app, the connector, Postgres and Loki in single-tenant deployments.

## Current state

- Compose networks carry plain `http` between services: the connector calls `http://lgtm:3100` (Loki), `http://lgtm:9090` (Prometheus) and `http://lgtm:3000` (Grafana) from `connector/app/agent.py` (lines 19 to 21), and `ORDERS_SYNC_URL` defaults to `http://orders-sync:8080` in `connector/app/flow.py`.
- Postgres (M01) and the web app (M04) do not exist yet.

## Scope

- An internal certificate authority for the single-tenant profile, generated at install time, with certs mounted from a secret volume (never in the repo).
- Loki, Prometheus, Grafana and Postgres configured for TLS on their listeners where the image supports it; a TLS sidecar or the edge proxy's upstream mode otherwise.
- Clients updated: URLs in `connector/app/agent.py` and `connector/app/flow.py` change to `https://` through an env key `CINIPAL_INTERNAL_TLS=1`; the agent's `LOKI_URL` etc. follow the same key.
- The multi-tenant profile is out of scope of this requirement; the ticket keeps its http default and a test that the flag is off by default.

## Acceptance criteria

- [ ] REQ-DEP-165: with `CINIPAL_INTERNAL_TLS=1`, the connector, Loki, Prometheus, Grafana and the web app connect only over TLS (a live check `scripts/internal_tls_check.py` with a plain connection refused).
- [ ] REQ-DEP-165: Postgres connections use `sslmode=verify-full` (test on the connection string builder).
- [ ] The internal CA key is not in the repo or in any image layer (test scans the Dockerfiles and the build context).
- [ ] With the flag off, the stack behaves as today (unit test on URL builders).

## Tests

- Unit tests `tests/test_internal_tls.py`: URL builders with flag on and off; connection string `sslmode`; no CA key in the build context.
- `scripts/internal_tls_check.py` is a live check (unlocked), run on a host.
- No e2e change.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.

- Depends on the edge proxy from M17-02 for the CA handling pattern.
- Question: can Loki and Prometheus in the lgtm image take TLS listeners, or do they need a sidecar? This is a spike at the start of the ticket and may change the size. **Default (applies unless the owner objects):** spike first; add a sidecar if they cannot.
- Soft link: M04-01 (web app as a client of internal TLS); until then only the connector, Loki and Postgres links are covered.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-165 | Traversal service-to-service traffic shall be TLS-encrypted in single-tenant deployments. | T |
