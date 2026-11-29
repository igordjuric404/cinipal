---
runbook: stale-prices
date: 2026-11-06
service: orders-sync
---
# Incident note: stale prices, 6 Nov 2026

Service: `orders-sync`. On call: Ana. Status: resolved.

## What happened

The nightly price import (`price-import`) reset the price cache (`price-cache`).
Old prices were served for 22 minutes.

## Fix

Cache rebuild (`rebuild_price_cache` on `orders-sync`). It worked again.

## Follow-up

PR #482 is still not merged. This will happen again after a nightly import.
