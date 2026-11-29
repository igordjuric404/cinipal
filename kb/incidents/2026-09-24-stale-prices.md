---
runbook: stale-prices
date: 2026-09-24
service: orders-sync
---
# Incident note: stale prices, 24 Sep 2026

Service: `orders-sync`. On call: Ana. Status: resolved.

## What happened

Same pattern: the nightly price import (`price-import`) reset the price cache
(`price-cache`). The alert fired 4 minutes after the import started.

## Fix

Cache rebuild (`rebuild_price_cache` on `orders-sync`), as in the runbook.

## Follow-up

Asked the Pricing team to give PR #482 a review date.
