---
id: M10-15
title: Setup checklist gate and per-integration connection health
epic: M10
priority: P1
status: done
size: S
depends_on: [M02-03]
reqs: [REQ-VIS-156, REQ-VIS-159]
---

## Goal

Show a setup checklist that lists each integration with its status and a Connect action, hold investigations back while the checklist is open, and show connection health per integration with counts of connected and needs-attention connections.

## Current state

- No setup checklist exists. `make preflight` (`e2e/preflight.py`, run by `make preflight` and `make preflight-click`) checks tokens and scopes once, by hand.
- `connector/app/main.py` `GET /healthz` (about line 115) reports Socket Mode status only.
- The only integrations are the fixed stack (Grafana/Loki/Prometheus via `cinipal-logs` and `cinipal-metrics`, Slack). There is no connection model; M02 adds connector plugins with `health()`.
- Indexing of knowledge is M10-01 and M10-02 (the search index), which is what the checklist waits for.

## Scope

- Table `connections(id uuid pk, org_id uuid not null, integration text, status text check in (connected, needs_attention, not_connected, indexing), last_checked_at, detail text (redacted), created_at)`. Filled by each connector's `health()` (M02) and by preflight.
- Checklist state `setup_checklist(org_id, state text check in (open, closed), closed_at)`. It is `open` until every required integration is `connected` and the knowledge index is built (VIS-156 "closes once indexing finishes").
- Gate: `flow.py` `on_channel_created()` and mention handling check the checklist; while open, they post the checklist message instead of starting an investigation.
- Checklist message (Block Kit) with one row per integration, status, and a Connect action (`connect_integration`, action id) that opens the connection flow owned by M04 (web) or the setup command in Slack.
- Health view: counts of `connected` and `needs_attention` per integration on `GET /healthz?detail=connections` and on the M04 page (REQ-VIS-159).

## Acceptance criteria

- [x] With one required integration `not_connected`, a new alert channel gets the checklist message and no investigation starts (REQ-VIS-156).
- [x] The Connect action is present for each missing integration (REQ-VIS-156).
- [x] When all required integrations are `connected` and indexing is complete, the checklist closes and the next alert starts an investigation.
- [x] `GET /healthz?detail=connections` returns connected and needs-attention counts per integration (REQ-VIS-159).
- [x] `detail` text never contains a token (the redaction in `messages.py` `redact()` applies).
- [x] The existing `/healthz` response shape stays the same for the locked e2e checks (default call unchanged).

## Tests

- Unit (`tests/test_setup_checklist.py`, new): gate decision table, closes on indexing done, Connect action per missing integration, counts.
- Unit (`tests/test_messages.py`, extended): checklist block layout within Slack limits.
- Live check (new file `scripts/setup_checklist_check.py`, not locked): run with one integration disconnected.
- `make preflight` behaviour is unchanged (`e2e/preflight.py` is locked; do not edit it).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-156 | Investigations shall not start while the setup checklist is open; each missing integration shall offer a Connect action and the checklist closes once indexing finishes. | T |
| REQ-VIS-159 | Connection health shall be visible per integration, with counts of connected and needs-attention connections. | T |

## Notes

- The per-integration list depends on M02 (connector plugins) and M09 (core integrations). Before M02 lands, the list holds Slack and the Grafana stack only.
- This is the most user-facing gate in the epic: a stuck checklist blocks every investigation. The gate needs an override for the demo stack (`make demo-ready` must still work). QUESTION below.
- The `e2e/` checks start investigations; with the gate on they would stop. Keep the checklist closed in the demo stack state (set during `make up`), and document it in `docs/DEV-CHANGES.md` when built.
- Question: Should an admin be able to skip the checklist with a recorded reason? The spec does not allow skipping. **Default (applies unless the owner objects):** no skip.
- Question: Is "indexing" the knowledge index of M10-02, or the connector's first health pass? The plan uses the knowledge index. **Default (applies unless the owner objects):** yes.
- Soft link: M04-14 (Settings shell where the health view and the Connect action live); until then health is read from GET /healthz?detail=connections only and no Connect action is shown.
- Soft link: M09-02 (Grafana connection as a listed integration); until then the checklist lists Slack and the local stack only.
