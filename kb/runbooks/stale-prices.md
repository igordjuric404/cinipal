---
alerts: [StalePrices]
summary: StalePrices runbook for old prices after a price-cache reset or supplier feed problem; check cache age, import lines and supplier lag before rebuild_price_cache.
---

# Runbook: stale prices on orders-sync

Alert: `StalePrices` (`orders_sync_stale_price_ratio > 0.2`).

## Known pattern

Seen 6 times since August 2026. Each time the nightly price import (`price-import`)
reset the price cache (`price-cache`). After the reset, the cache served old prices.
A cache rebuild fixed it each time. Past notes: the files in `incidents/` with
`runbook: stale-prices` in their front matter.

The lasting fix is PR #482: the import fills a new cache and swaps it in, instead of
resetting the live cache. PR #482 is not merged yet.

## Check

1. Look at `orders_sync_stale_price_ratio` for the last hour. When did it jump?
2. Look at the `orders-sync` logs around that time. Look for lines of the import job
   and of the cache. Find the line that shows the cache reset.
3. Check that the jump comes right after that line.
4. Other loud errors may be present. Check whether they started before the jump and
   whether they changed at the jump. If not, they are not the cause.

## When this runbook does not apply

The same alert can come from a supplier feed instead of the cache:

- There is no import job and no cache reset near the jump. `orders_sync_price_cache_age_seconds`
  stays normal (the cache refreshes on time).
- The stale lines name a feed (`feed=<name>`), and `supplier-sync` logs errors or
  warnings for that feed. `orders_sync_supplier_sync_lag_seconds` grows.

Then a cache rebuild does not help: the cache only gets the old prices again. Read the
`supplier-sync` lines for that feed and pick the fix from the service card. If the
supplier's own API is down, no action on the list fixes it.

## Fix

Action `rebuild_price_cache` on `orders-sync`. It needs an Approve click.
After the fix, `orders_sync_stale_price_ratio` drops under 0.05 within about a minute.

## Do not

- Do not restart `orders-sync` for this. A restart loads the same reset cache.
- Do not touch `payment-webhook`. Its TLS errors are a separate, known problem.
