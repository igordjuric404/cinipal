---
id: prod-2026-12-20-checkout-pool
alert: OrdersSyncErrors
service: orders-sync
component: database
trigger: null
fix_action: restart_worker_pool
fired_at: 2026-12-20T14:10:00Z
window_start: 2026-12-20T14:05:00Z
window_end: 2026-12-20T14:25:00Z
---

## Root Cause
Connection pool orders-writer-77 exhausted after leaked transactions (leaked token sk-ant-secret1234567890abcdef).

## Causal Chain
- OrdersSyncErrors fired at 14:10 UTC | grafana://alerts/OrdersSyncErrors
- Pool orders-writer-77 hit 100% saturation with xoxb-12345-67890-abcdef | loki://orders-sync/14:09Z
