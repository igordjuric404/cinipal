---
id: M06-05
title: Outbound integration call audit
epic: M06
priority: P1
status: done
size: S
depends_on: [M06-01, M06-02]
reqs: [REQ-DEP-065]
---

## Goal

Each outbound HTTP call to an integration or to `orders-sync` is recorded with method, URL, request body size and hash, status and outcome, tagged `audit: true`.

## Current state

- `connector/app/flow.py` `execute()` (around line 362) calls `orders-sync` through `urllib` with `X-Approved-By` and `X-Proposal-Id`. Only the outcome `fix_executed` is logged.
- `agent/bin/cinipal-logs` calls Loki through curl; no record is kept per call.
- No `audit: true` tag exists.

## Scope

- A thin outbound client in `connector/app/outbound.py` (and the M02 tool server client when it exists) that wraps every call and writes `integration_call` events: `method`, `url` (scheme, host, path; query string removed), `request_body_bytes`, `request_body_sha256`, `status`, `outcome` (`success`, `error`), `duration_ms`, `integration_key`, `action_id` (when the call is part of an action), `audit: true`.
- Request body content is not stored (see Notes).
- Use M06-02 redaction on the URL path and on error text.

## Acceptance criteria

- [ ] Every `orders-sync` call from `execute()` writes one `integration_call` event with method, URL without query, body size and hash, status and outcome.
- [ ] Query strings with tokens never appear in the stored URL (test).
- [ ] A transport error writes outcome `error` and the redacted message.
- [ ] Each record carries `audit: true`.

## Tests

- Unit tests in `tests/test_outbound_audit.py` (new, unlocked): URL stripping, hash, body size, error path, using a fake transport. No network.
- `make test`, `make lint`.
- `make e2e-demo` (no Slack, no model) to confirm the fix call still runs and emits the record.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-065 | When `enableAuditLogging` is true, the Satellite shall log method, URL, request body, status code, integration key and outcome for each external HTTP request, tagged `"audit": true`. | R |

## Notes

- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): the requirement asks for the request body, but REQ-GOV-097 excludes what was sent to the tool. This ticket stores body size and SHA-256 only. Owner must confirm.
- Integration access logs are shown outside the Audit API by the spec (REQ-DEP-127, P2). Storing them here in `audit_events` is a choice; confirm whether they should be hidden from the M06-08 API by default.
- Cross-epic: the gateway (M17) may route this traffic; the client must stay in front of the gateway.
- Soft link: M02-05 (the tool server client, the single outbound path); until then `outbound.py` wraps the connector's own HTTP calls.
