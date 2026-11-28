# Service card: orders-sync

Company: Acme (fictional). Team: Pricing. On-call engineer: Ana.

## What it does

`orders-sync` serves the current price of each product to the shop.
Endpoint: `GET /prices/{sku}`. Prices come from an in-memory price cache.
A nightly job, the price import, loads new prices from the supplier feed.

## Components

Use exactly these names when you name a component.

| Component | What it is |
|---|---|
| `price-cache` | In-memory cache of prices. The shop reads prices from it. |
| `price-import` | The nightly price import job. It loads supplier prices and touches the cache. |
| `payment-webhook` | Receives payment callbacks from the payment provider. Separate service, same cluster. |
| `orders-api` | The HTTP layer of `orders-sync` (`/prices/{sku}` and the admin endpoints). |
| `database` | The orders database. Source of truth for orders, not for prices. |

## Owners

- `price-cache`, `price-import`, `orders-api`: team Pricing (Ana is on call).
- `payment-webhook`: team Payments.
- `database`: team Platform.

## Dashboards and alerts

- Grafana (address in `GRAFANA_URL`). Use Explore with the Loki and Prometheus data sources.
- Alert rule `StalePrices`: fires when `orders_sync_stale_price_ratio > 0.2`.

## How to query (read-only)

Two helper commands. They only read.

```
nucipal-logs '<LogQL>' [--since 1h] [--limit 200]
nucipal-metrics '<PromQL>' [--since 1h]
```

Log label: `service_name`. Values: `orders-sync`, `payment-webhook`.

```
nucipal-logs '{service_name="orders-sync"}' --since 1h
nucipal-logs '{service_name="orders-sync"} |= "cache"' --since 1h
nucipal-logs '{service_name="payment-webhook"}' --since 2h --limit 50
```

Metrics:

| Metric | Meaning | Normal |
|---|---|---|
| `orders_sync_stale_price_ratio` | Share of price reads that return an old price (0 to 1). | under 0.05 |
| `orders_sync_price_cache_age_seconds` | Age of the price cache. | small, grows slowly |

```
nucipal-metrics 'orders_sync_stale_price_ratio' --since 1h
nucipal-metrics 'orders_sync_price_cache_age_seconds' --since 1h
```

## Fixes that need an Approve click

| Action | Target | When |
|---|---|---|
| `rebuild_price_cache` | `orders-sync` | Prices are stale after the cache was reset. See `runbooks/stale-prices.md`. |
| `restart_service` | a service | Process is stuck. Last resort. |
| `none` | - | No safe fix, or not our problem. |
