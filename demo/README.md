# demo: orders-sync and its telemetry

Status: **runs**. Rung 1 (`make e2e-demo`) passed 3 times in a row on
28 Nov 2026, 21:47 to 21:49 Belgrade time. Image `grafana/otel-lgtm` was
v0.41.2 with Grafana 13.3.1 (the image is not pinned).
Measured: fault call to "firing" 8.1 s, 14.1 s, 8.0 s; fix call to "normal"
9.1 s, 12.1 s, 12.1 s.

Fictional Acme service `orders-sync`, a load generator inside it, and one
`grafana/otel-lgtm` container (Grafana, Loki, Prometheus). The contract is in
`docs/build-spec.md`, section 4.1.

## Start it alone

From the repo root:

```
docker compose -p cinipal -f demo/compose.yml up -d --build
docker compose -p cinipal -f demo/compose.yml ps
curl -s localhost:8080/healthz
```

`orders-sync` is healthy only after it writes about 2 hours of mock log
history. lgtm takes 30 to 90 seconds to start.

Fault and fix by hand:

```
curl -s -X POST localhost:8080/admin/fault/nightly-price-import
curl -s -X POST localhost:8080/admin/fix/rebuild-price-cache -H 'X-Approved-By: U000ANA' -H 'X-Proposal-Id: p-1'
curl -s localhost:8080/admin/audit
curl -s -X POST localhost:8080/admin/reset
```

Stop: `docker compose -p cinipal -f demo/compose.yml down`.

## URLs for other containers on `cinipal_default`

Checked from a separate container on the network (all HTTP 200):

| Key | Value | Check |
|---|---|---|
| `LOKI_URL` | `http://lgtm:3100` | `GET /ready` |
| `PROM_URL` | `http://lgtm:9090` | `GET /-/ready` |
| `GRAFANA_URL` | `http://lgtm:3000` | `GET /api/health` |

Loki and Prometheus are not published to the host. From the host, use
Grafana on port 3000 (Explore), or the Grafana data source proxy:
`http://localhost:3000/api/datasources/proxy/uid/loki/...` and
`.../uid/prometheus/...`.

## Labels

Checked on the running system:

- Logs: the only indexed label is `service_name`. Its values are
  `orders-sync` and `payment-webhook`. Level is in `severity_text`
  (structured metadata): `INFO`, `WARN`, `ERROR`. Loki also adds
  `detected_level` (`info`, `warn`, `error`). Log attributes such as
  `component` and `sku` are structured metadata too.
- Metrics: the series is
  `orders_sync_stale_price_ratio{job="orders-sync", service_name="orders-sync"}`.
  `orders_sync_price_cache_age_seconds` has the same labels.
- Mock history: Loki holds `orders-sync` lines and `payment-webhook`
  `TLS handshake error` lines from 2 hours before the app start.
- The `payment-webhook` TLS errors continue live, before and after the fault.

## Example queries

LogQL (stale-price warnings):

```
curl -sG http://lgtm:3100/loki/api/v1/query_range \
  --data-urlencode 'query={service_name="orders-sync"} |= "stale price served"' \
  --data-urlencode 'since=30m' --data-urlencode 'limit=20'
```

PromQL (current stale ratio):

```
curl -sG http://lgtm:9090/api/v1/query \
  --data-urlencode 'query=max(orders_sync_stale_price_ratio{job="orders-sync"})'
```

## Alert rule state (anonymous Viewer)

```
curl -s http://lgtm:3000/api/prometheus/grafana/api/v1/rules \
  | jq '.data.groups[].rules[] | select(.name=="StalePrices") | .state'
```

This call needs no login. It also works from the host on
`http://localhost:3000`. The state is `inactive`, `pending` or `firing`.
The rule shows `"provenance": "file"`: Grafana loads it from the mounted
file. It lives in folder `Acme`, group `orders-sync`, uid `stale-prices`.

## What the app does

The status line at the top is for the first version (one fault). The version
with 7 fault kinds (feature C) has not run on Docker yet.

- One container simulates two services: `orders-sync` and `payment-webhook`.
  Each has its own OTLP `service.name` for logs and metrics.
- Load generator: 4 price lookups and 4 order requests per second, and 2
  payment callbacks per second.
- Background noise all day: harmless WARN lines from 5 components, and the
  `payment-webhook` `TLS handshake error ...` at ERROR every 3 to 8 seconds.
  No noise line moves an alert metric.
- Faults: `POST /admin/fault/{kind}` with an optional JSON body of the
  parameter. A missing parameter gets a random value. Kinds and parameters:
  `stale-price-import` (`batch`), `supplier-rate-limit` (`supplier`),
  `supplier-outage` (`supplier`), `db-pool-exhausted` (`pool`),
  `bad-feature-flag` (`flag`), `queue-consumer-stuck` (`consumer`),
  `webhook-key-rotated` (`key_id`). `nightly-price-import` is an alias of
  `stale-price-import`.
- `POST /admin/fault/random` starts a random kind and answers only
  `{"started": true}`. With `?dry=1` it answers `{"kind": ...}` and starts nothing.
- `GET /admin/state` shows the active faults. `POST /admin/reset` clears them
  and the audit list.
- Each fault logs lines that name its parameter value, moves its own alert
  metric, and starts one more warning in another component that is not the cause.
- Fixes: `POST /admin/fix/{path}` with a JSON body and `X-Approved-By` and
  `X-Proposal-Id` (else 400). Paths and their parameter: `rebuild-price-cache`
  (none), `lower-sync-rate` (`supplier`), `restart-worker-pool` (`pool`),
  `disable-flag` (`flag`), `restart-consumer` (`consumer`),
  `reload-signing-key` (`key_id`). Every call to a known path with both
  headers goes into `GET /admin/audit`, also a refused one. Only the right path with the right value heals the fault.
  The header values are never written to the logs.
- `supplier-outage` has no fix on the list: it ends only with a reset.
- Mock history: about 2 hours of older log lines only. No older metric
  points (Prometheus rejects old samples by default).
- If the app restarts while lgtm keeps its data, Loki can reject the history
  lines as too old for the stream. That is harmless.

## Alert files

`grafana/alerting/stale-prices.yaml`, mounted at
`/otel-lgtm/grafana/conf/provisioning/alerting/`. Rule `StalePrices`
(`max(orders_sync_stale_price_ratio) > 0.2`, every 10 s, pending 0), webhook
contact point to `http://standin:8090/alert` with resolved messages on,
policy `group_wait` 0s, `group_interval` 10s, `repeat_interval` 5m.

`grafana/alerting/more-alerts.yaml` adds 3 rules in the same style, folder
`Acme` (the contact point and policy above route them too):

| Rule | Condition |
|---|---|
| `OrdersSyncErrors` | `max(orders_sync_request_error_ratio) > 0.2` |
| `OrderQueueBacklog` | `max(orders_sync_queue_backlog) > 200` |
| `PaymentWebhookFailures` | `max(payment_webhook_failure_ratio) > 0.2` |

Other metrics: `orders_sync_price_cache_age_seconds`,
`orders_sync_supplier_sync_lag_seconds`, `orders_sync_db_pool_usage_ratio`.

## Dashboard

`grafana/dashboard-provider.yaml` is mounted as one more provider file in
`/otel-lgtm/grafana/conf/provisioning/dashboards/`. It loads
`grafana/dashboards/acme-overview.json` (mounted at `/otel-lgtm/acme-dashboards`):
uid `acme-overview`, at `http://localhost:3000/d/acme-overview`. It has a panel
for each metric and a panel of WARN and ERROR lines.
