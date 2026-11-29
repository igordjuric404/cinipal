---
runbook: stale-prices
date: 2026-10-02
service: orders-sync
---
# Incident note: stale prices, 2 Oct 2026

Service: `orders-sync`. On call: Ana. Status: resolved.

## What happened

Same pattern as 14 Aug. The nightly price import (`price-import`) reset the price
cache (`price-cache`). `StalePrices` fired. This was the 5th time since August.

During the incident, `payment-webhook` logged many `TLS handshake` errors at ERROR
level. We lost 20 minutes on them. They are a known, separate problem: the payment
provider rotates a certificate and some callbacks fail the handshake. They started
days earlier, did not change during the incident, and do not touch prices.
Team Payments owns them.

## Fix

Cache rebuild (`rebuild_price_cache` on `orders-sync`). It fixed the incident again.

## Follow-up

PR #482 (import fills a new cache and swaps it in) is the lasting fix.
Until it is merged, expect this again after a nightly import.
