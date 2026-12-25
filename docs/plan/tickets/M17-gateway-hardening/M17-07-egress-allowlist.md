---
id: M17-07
title: Egress allow list for Cinipal services
epic: M17
priority: P1
status: todo
size: M
depends_on: []
reqs: [REQ-INT-016]
---

## Goal

Make the gateway's outbound HTTP client refuse destinations by default. D18 supersedes the empty-list behavior in REQ-INT-016.

## Current state

- Outbound HTTP today is direct: the connector calls `ORDERS_SYNC_URL` (`connector/app/flow.py`), and the agent calls Loki, Prometheus and Grafana on compose hostnames (`connector/app/agent.py`). The agent is on the same network and has read tools only.
- No egress allowlist exists anywhere. No per-integration allowlist exists (gap note for REQ-INT-016).
- The gateway is the target-architecture component that makes external calls (blueprint section 4). Until it exists, the allowlist sits in the M02 tool layer's HTTP client.

## Scope

- Config key `domainAllowList` holds host patterns. An empty or omitted list denies requests unless an admin explicitly enables the D18 allow-all flag.
- One HTTP client wrapper `gateway/http.py` (or the M02 tool layer's client) that checks the host against the list before the socket opens. A host not matched is an error with a clear message, and an event is written.
- Admin-set destinations: the list is written only by an admin through the M04 settings or the declarative file; agents cannot change it.
- Matching: exact host, or `*.suffix` pattern. IP literals and private ranges are refused unless listed.

## Acceptance criteria

- [ ] REQ-INT-016: with a non-empty list, a request to an unlisted domain is rejected before any socket is opened (unit test with a fake transport that records calls).
- [ ] An empty or omitted list makes no transport call by default; the explicit admin allow-all flag opts in to the legacy behavior (unit tests).
- [ ] IP literals and private ranges are refused unless listed (unit test).
- [ ] Each refusal writes an event with the host (no URL query string, no token).

## Tests

- New unit tests `tests/test_egress.py`: fake transport, empty and non-empty lists, pattern matching, private IP refusal. No network.
- `make test` and `make lint` green.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-016 | The Satellite shall reject an HTTP request to a domain not matched by `domainAllowList` before executing it, and shall allow all domains when the list is empty. | R |

## Notes

- Depends on M02 for the tool layer's HTTP client; the gateway wrapper can start as a plain module.
- The audit record for each request is M17-08.
- Soft link: M02-05 (the tool layer's HTTP client, which should adopt this wrapper); until then the gateway wrapper is used alone.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-039 | Traversal shall restrict Connector egress to destinations configured by org admins and shall route redirects only to allowed destinations. | T |
