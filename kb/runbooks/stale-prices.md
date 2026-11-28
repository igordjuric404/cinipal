# Runbook: stale prices on orders-sync

Alert: `StalePrices` (`orders_sync_stale_price_ratio > 0.2`).

## Known pattern

Seen 6 times since August 2026. Each time the nightly price import (`price-import`)
reset the price cache (`price-cache`). After the reset, the cache served old prices.
A cache rebuild fixed it each time. Past notes: `incidents/2026-08-14-stale-prices.md`,
`incidents/2026-10-02-stale-prices.md`.

The lasting fix is PR #482: the import fills a new cache and swaps it in, instead of
resetting the live cache. PR #482 is not merged yet.

## Check

1. Look at `orders_sync_stale_price_ratio` for the last hour. When did it jump?
2. Look at the `orders-sync` logs around that time. Look for lines of the import job
   and of the cache. Find the line that shows the cache reset.
3. Check that the jump comes right after that line.
4. Other loud errors may be present. Check whether they started before the jump and
   whether they changed at the jump. If not, they are not the cause.

## Fix

Action `rebuild_price_cache` on `orders-sync`. It needs an Approve click.
After the fix, `orders_sync_stale_price_ratio` drops under 0.05 within about a minute.

## Do not

- Do not restart `orders-sync` for this. A restart loads the same reset cache.
- Do not touch `payment-webhook`. Its TLS errors are a separate, known problem.
