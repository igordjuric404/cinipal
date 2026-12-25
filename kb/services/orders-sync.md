---
summary: orders-sync service card with components, alert rules StalePrices OrdersSyncErrors OrderQueueBacklog, metrics, log queries and fix actions.
---

# Service card: orders-sync

Company: Acme (fictional). Team: Pricing and Orders. On-call engineer: Ana.

## What it does

`orders-sync` serves the current price of each product to the shop
(`GET /prices/{sku}`) and takes checkout quotes and orders (`POST /checkout/quote`,
`POST /orders`). Prices come from an in-memory price cache. Two jobs fill it: the
supplier sync pulls price updates from the supplier feeds all day, and the nightly
price import loads a full price list. New orders go through the order queue to the
order consumers.

## Components

Use exactly these names when you name a component.

| Component | What it is |
|---|---|
| `price-cache` | In-memory cache of prices. The shop reads prices from it. Refreshed every 30 s. |
| `price-import` | The nightly price import job (it logs as `nightly-price-import`). It loads supplier prices and touches the cache. |
| `supplier-sync` | Pulls price updates from the supplier feeds over their HTTP APIs, all day. Lines name the feed: `feed=<name>`. |
| `orders-api` | The HTTP layer of `orders-sync`: `/prices/{sku}`, `/checkout/quote`, `/orders`, and internal calls. |
| `database` | The orders database and its connection pools (`pool=<name>`). Source of truth for orders, not for prices. |
| `feature-flags` | The feature flags of `orders-sync` (`flag <name>`). A flag turns a code path on or off. |
| `order-queue` | The queue of new orders. One consumer per partition (`consumer <name>`), in the group `orders-sync`. |
| `payment-webhook` | A separate service in the same cluster. See `services/payment-webhook.md`. |

Most log lines start with their component name, for example `supplier-sync: ...`.
Request lines (`GET /prices/...`) belong to `orders-api`. `stale price served` lines
belong to `price-cache`. Each line also has the metadata `component` and `severity_text`.

## Owners

- `price-cache`, `price-import`, `supplier-sync`, `orders-api`: team Pricing (Ana is on call).
- `feature-flags`, `order-queue`: team Orders.
- `database`: team Platform.
- `payment-webhook`: team Payments.

## Alerts and metrics

Grafana dashboard: "Acme orders-sync and payment-webhook" (uid `acme-overview`).

| Alert | Rule |
|---|---|
| `StalePrices` | `max(orders_sync_stale_price_ratio) > 0.2` |
| `OrdersSyncErrors` | `max(orders_sync_request_error_ratio) > 0.2` |
| `OrderQueueBacklog` | `max(orders_sync_queue_backlog) > 200` |

| Metric | Meaning | Normal |
|---|---|---|
| `orders_sync_stale_price_ratio` | Share of price lookups in the last 10 s that served an old price (0 to 1). | under 0.05 |
| `orders_sync_price_cache_age_seconds` | Age of the data in the price cache. | under 60 |
| `orders_sync_supplier_sync_lag_seconds` | Seconds since the slowest supplier feed was last in sync. | under 60 |
| `orders_sync_request_error_ratio` | Share of order API requests in the last 10 s with a 5xx status (0 to 1). | 0 |
| `orders_sync_db_pool_usage_ratio` | Highest share of connections in use over the database pools (0 to 1). | under 0.4 |
| `orders_sync_queue_backlog` | Messages waiting in the order queue, all partitions. | under 30 |

Metric labels: `job` and `service_name` (`orders-sync`).

## How to query (read-only)

Two helper commands. They only read.

```
cinipal-logs '<LogQL>' [--since 1h] [--limit 200]
cinipal-metrics '<PromQL>' [--since 1h]
```

Log label: `service_name`. Values: `orders-sync`, `payment-webhook`.

```
cinipal-logs '{service_name="orders-sync"} | severity_text=~"WARN|ERROR"' --since 15m
cinipal-logs '{service_name="orders-sync"} | component="supplier-sync"' --since 15m
cinipal-logs '{service_name="orders-sync"} |= "cache"' --since 30m
cinipal-logs '{service_name=~"orders-sync|payment-webhook"} | severity_text="ERROR"' --since 15m --limit 100
```

```
cinipal-metrics 'orders_sync_stale_price_ratio' --since 30m
cinipal-metrics 'orders_sync_request_error_ratio' --since 30m
```

Summary lines every 10 s show normal traffic: `orders-api: N order requests in the last
10s, M failed`, `order-queue: backlog N messages, K of 3 consumers committing`. The
supplier sync logs a `sync round` line every 30 s.

## Known background warnings

These show up all day. They are harmless and are not incidents:

- `orders-api: slow request GET /prices/... took ...ms`
- `order-queue: message ... redelivered after ack timeout (attempt 2)`
- `supplier-sync: N price rows with an unknown currency skipped`
- `feature-flags: unknown flag promo_banner asked by client ...`
- In `payment-webhook`: `TLS handshake error ...` and `duplicate callback ignored ...`
  (see `services/payment-webhook.md`).

## Fix actions (they need an Approve click)

This is the fixed list. The Approve button runs exactly the chosen action with its
parameter, as the person who clicks. Copy the parameter value exactly from the logs.

| Action | Parameter | Target | What it does |
|---|---|---|---|
| `rebuild_price_cache` | none | `orders-sync` | Rebuilds the price cache from today's prices. Helps when the cache itself holds old data (after a reset, or an old snapshot). It does not fetch anything new from a supplier feed. |
| `lower_sync_rate` | `supplier`: the feed name (`feed=<name>`) | `orders-sync` | Lowers how often supplier-sync calls that one feed (600 to 240 calls per minute). For a feed that refuses our calls because we call it too often. It does not help a feed that is down. |
| `restart_worker_pool` | `pool`: the pool name (`pool=<name>`) | `orders-sync` | Restarts the workers of one database connection pool. The connections they hold close and go back to the pool. |
| `disable_flag` | `flag`: the flag name | `orders-sync` | Turns one feature flag off. |
| `restart_consumer` | `consumer`: the consumer name | `orders-sync` | Restarts one order queue consumer. It rejoins the group and goes on from its last committed offset. |
| `reload_signing_key` | `key_id`: the key id (`kid=<id>`) | `payment-webhook` | See `services/payment-webhook.md`. |
| `restart_service` | none | a service | Restarts a whole process. Last resort. It is not on the Approve list: a person runs it by hand. |
| `none` | none | - | No action on this list removes the cause, or the cause is outside Acme (for example a supplier's own API is down). A person decides. |
