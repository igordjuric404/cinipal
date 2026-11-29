---
runbook: stale-prices
date: 2026-08-29
service: orders-sync
---
# Incident note: stale prices, 29 Aug 2026

Service: `orders-sync`. On call: Ana. Status: resolved.

## What happened

Second time. The nightly price import (`price-import`) reset the price cache
(`price-cache`) at 02:05. Old prices were served for 31 minutes.

## Fix

Cache rebuild (`rebuild_price_cache` on `orders-sync`). The stale price ratio was
back under 0.05 a minute later.

## Follow-up

PR #482 is open. Until it is merged, a rebuild is the fix.
