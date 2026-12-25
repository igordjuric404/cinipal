---
alerts: [OrdersSyncErrors]
summary: OrdersSyncErrors runbook for an exhausted database connection pool; check pool usage and waiting errors before restart_worker_pool.
---

# Runbook: a database connection pool is used up (orders-sync)

Alert: `OrdersSyncErrors` (`orders_sync_request_error_ratio > 0.2`).

## Known pattern

Seen once before, in September 2026 (`incidents/2026-09-17-db-pool.md`). The workers
of one connection pool kept their transactions open and did not give their connections
back. The pool was full, and order requests timed out while they waited for a
connection (HTTP 503). Restarting the workers of that pool fixed it within a minute.

## Check

1. Look at `orders_sync_request_error_ratio` and `orders_sync_db_pool_usage_ratio` for the
   last 30 minutes. In this pattern the pool usage is at 1.0 when the errors start.
2. Look at the `orders-api` errors. In this pattern they say `waiting for a db
   connection, pool=<name>`.
3. Look at the `database` lines for that pool: `at capacity`, and connections held by
   idle workers.
4. If the pool usage is normal, this is not the pattern. Look for another cause of the errors.

## Fix

Action `restart_worker_pool` with the parameter `pool` = the pool name from the logs.
It needs an Approve click. After the fix, the error ratio drops to 0 within about a
minute.

## Do not

- Do not restart `orders-sync` for this. A restart drops orders in flight.
- Do not make the pool bigger during the incident. The database has a hard limit.
