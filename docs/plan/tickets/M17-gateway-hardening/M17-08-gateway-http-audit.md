---
id: M17-08
title: Gateway HTTP audit records, secret-free
epic: M17
priority: P1
status: todo
size: M
depends_on: [M06-01, M06-02, M17-07]
reqs: [REQ-INT-017, REQ-INT-018]
---

## Goal

When audit logging is on, record every external HTTP request (method, URL, body, status, integration key, outcome) without ever writing an authentication secret.

## Current state

- There is no HTTP audit log. `events.jsonl` records agent turns and their output, not HTTP calls (gap note for REQ-INT-017). The gateway audit table (spec item 052) is not built.
- `connector/app/messages.py` `redact()` (line 37) and `redact_all()` (line 51) remove token patterns and secret forms from error text and Slack posts. No audit log exists to apply them to (REQ-INT-018 partial).
- Turn output, including log excerpts, is kept in `events.jsonl` on the `connector-data` volume with no retention rule.

## Scope

- Config flag `enableAuditLogging` (default off). When on, the M17-07 client writes one audit record per request: `audit: true`, `method`, `url` (query string redacted), `body` (redacted, or omitted when the owner decides), `status`, `integration_key`, `outcome`, `ts`.
- Storage: rows in the M06 audit table (append-only), not in `events.jsonl`.
- Header handling: `Authorization`, `Cookie`, `X-*` token headers and any value matching the secret forms in `messages.py` are stripped before the record is built; a test covers each form.

## Acceptance criteria

- [ ] REQ-INT-017: with `enableAuditLogging` true, every request produces one record with all listed fields and `audit: true` (unit test with fake transport).
- [ ] REQ-INT-017: with the flag off, no audit record is written.
- [ ] REQ-INT-018: no record contains an `Authorization` header value, a cookie or any token matching the secret forms (test with planted secrets in headers, URL and body).
- [ ] Audit rows carry `org_id`.

## Tests

- New unit tests `tests/test_audit_http.py`: record fields, secret stripping, flag off. No network.
- `make test` and `make lint` green.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-017 | With `enableAuditLogging` true, every HTTP request to an external integration shall be logged with method, URL, body, status code, integration key and outcome, tagged `"audit": true`. | R |
| REQ-INT-018 | Audit records from the Satellite shall never contain authentication secrets or tokens from request headers. | R |

## Notes

- Depends on M06 (audit log and redaction before storage). The redaction rule in M06 is the one this ticket relies on.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-040 | A Traversal Connector shall not store, cache or log request or response data, except responses buffered in memory for redaction. | T |
