---
id: M09-02
title: Grafana, Loki and Mimir connection
epic: M09
priority: P1
status: todo
size: M
depends_on: [M09-01, M09-15]
reqs: [REQ-INT-211, REQ-INT-105, REQ-KNW-007]
---

## Goal

Replace the local, tokenless Grafana, Loki and Prometheus reads with a Grafana connection that uses a Viewer service
account, and send the tenant header on every Loki and Mimir request. Add a read-only Grafana dashboard reader for guidance.

## Current state

- `agent/bin/cinipal-logs` (line 26) and `agent/bin/cinipal-metrics` (line 26) call `LOKI_URL` and `PROM_URL` with no
  auth and no `X-Scope-OrgID` header.
- `connector/app/agent.py` lines 19 to 21 pass `LOKI_URL`, `PROM_URL`, `GRAFANA_URL` (all `http://lgtm:*`) into the agent
  container. The local Grafana uses the admin password, which `CLAUDE.md` requires to stay `admin` for the health check.
  That password is not a service account.
- `connector/app/messages.py` line 31 (`DASHBOARD_PATH = "/d/acme-overview"`) only links the dashboard. No code reads dashboard JSON.
- `demo/grafana/` holds the dashboards and alert rules of the demo stack.

## Scope

- Connection type `grafana` (M09-01 registry): `connection.url` (the base URL), `secret_ref` for the Viewer token, and a
  second `write_secret_ref` for the Editor token. The Editor token is stored but no read path uses it. M03 action
  executor is the only future caller.
- URL check: the base URL is accepted only with no path beyond `/`, no `/api` and no query string.
- Grafana read client (tool server, M02 connector plugin): query Loki and Mimir and Prometheus-compatible endpoints
  through the Grafana datasource proxy or direct URL, with the Viewer token where Grafana is in front.
- Tenant header: connection field `org_id` for Loki and Mimir. When set, every request (query, query_range, labels,
  series) sends `X-Scope-OrgID: <org_id>`. When unset, no header is sent. The `cinipal-logs` and `cinipal-metrics` helpers
  get the same behaviour through the tool server; the agent keeps no credentials (blueprint rule 1).
- Dashboard reader (REQ-KNW-007, Grafana part): `GET /api/search` and `GET /api/dashboards/uid/<uid>` with the Viewer token.
  Returns a summary per dashboard (title, folder, panel titles, queries, datasource names) for the tool server.
  Storing it as a guidance document is M10 work (KNW E1 and E3).

## Acceptance criteria

- [ ] A Grafana connection with a Viewer token serves every read; no read path uses the Editor token (REQ-INT-211).
- [ ] A Grafana URL with a path (for example `https://host/grafana/d/x`) or with `/api` is refused (REQ-INT-211).
- [ ] With `org_id` set, every Loki and Mimir request carries `X-Scope-OrgID`; with it unset, no request carries the header (REQ-INT-105).
- [ ] The dashboard reader returns the panels and queries of a Grafana dashboard by uid, with the Viewer token (REQ-KNW-007, Grafana).
- [ ] The local demo stack still works with the connection set to the lgtm URL (the locked `e2e` tests are not changed).

## Tests

- Unit (`tests/test_grafana_connector.py`, new file): recorded HTTP fixtures (no network) for Loki and Mimir; assert the
  header on every call, and its absence when unset; URL validation; token selection (Viewer for reads).
- Dashboard summary: a recorded Grafana JSON fixture in `tests/`, not in `agent/fixtures/` (locked).
- Live check: a new unlocked script in `scripts/` that lists dashboards on the local stack. Do not add files to `e2e/`.
- `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-211 | Traversal Grafana connection shall use a service account token with the Viewer role for reads and Editor for writes, and the URL shall be the base Grafana URL. | T |
| REQ-INT-105 | A Traversal Mimir or Loki connection shall send the `X-Scope-OrgID` header on every request when an organization ID is set. | T |
| REQ-KNW-007 | Read dashboards from Datadog, Grafana and New Relic for dashboard guidance. | R |

## Notes

- REQ-KNW-007 names three vendors. This ticket covers Grafana only. Datadog and New Relic dashboard reads are not built
  here. Question: Split REQ-KNW-007 into vendor requirements, or leave Datadog and New Relic as later work? Until decided, **Default (applies unless the owner objects):** Grafana, Loki and Mimir now; Datadog and New Relic later.
  the requirement is only partly met.
- Environment on Grafana and Loki connections comes from M09-01 (REQ-INT-096).
- Cross-epic: the Grafana alert rules and `annotations` in the epic description are not in M9's items; they are not built here.
