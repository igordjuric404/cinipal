---
runbook: stale-prices
date: 2026-08-14
service: orders-sync
---
# Incident note: stale prices, 14 Aug 2026

Service: `orders-sync`. On call: Ana. Status: resolved.

## What happened

At 02:10 the nightly price import (`price-import`) started. It reset the price cache
(`price-cache`) before the new prices were ready. The shop served old prices to
customers for 47 minutes. `StalePrices` fired.

## Cause

`price-import` resets the live cache. This was the first time we saw it.

## Fix

Ana ran a cache rebuild (`rebuild_price_cache` on `orders-sync`).
The stale price ratio dropped under 0.05 within a minute.

## Follow-up

Change the import so it does not reset the live cache. Tracked as PR #482.
