---
runbook: stale-prices
date: 2026-09-11
service: orders-sync
---
# Incident note: stale prices, 11 Sep 2026

Service: `orders-sync`. On call: Ana. Status: resolved.

## What happened

The nightly price import (`price-import`) reset the price cache (`price-cache`) again.
The first responder restarted `orders-sync`. That did not help: the restarted process
loaded the same old cache. We lost 15 minutes.

## Fix

Cache rebuild (`rebuild_price_cache` on `orders-sync`). Prices were fresh again
within a minute.

## Lesson

Do not restart `orders-sync` for stale prices. Rebuild the cache.
