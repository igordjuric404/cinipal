---
id: M09-12
title: CloudWatch queries with region and log group limits
epic: M09
priority: P1
status: todo
size: S
depends_on: [M09-11]
reqs: [REQ-INT-076, REQ-INT-077]
---

## Goal

Make CloudWatch log queries run only in the regions set on the connection and only in the log groups on its allow list.

## Current state

- No CloudWatch access. Nothing in the repo queries CloudWatch.
- The reference uses static keys for CloudWatch (`docs/product/spec/01-integrations.md`, C-AUTH-1). Cinipal does not
  use them (REQ-INT-075, M09-11).

## Scope

- CloudWatch tools in the `aws` connector (M09-11), using the read role.
- Region list: `connection.regions` (one or more). Every query names a region; a region not in the list is refused before the call.
- Log group allow list: `connection.log_group_allow_list`. When set, a query for a log group not on the list is refused. Entries are exact names, or a prefix ending in `*`. When the list is empty or absent, no list check applies (REQ-INT-077).
- Both checks run in the tool server before the query is sent, and the decision is recorded in evidence.

## Acceptance criteria

- [ ] A query naming a region not in `regions` is refused and not sent (REQ-INT-076).
- [ ] With a non-empty allow list, a query for a log group not on it is refused and not sent (REQ-INT-077).
- [ ] With the allow list empty or absent, the log-group check is not applied and a query runs (REQ-INT-077).
- [ ] The prefix form `/aws/lambda/payments*` matches only that prefix.

## Tests

- Unit (`tests/test_cloudwatch_limits.py`, new file): region table; allow list exact and prefix; empty list. No network; the query call is a stub.
- `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-076 | A Traversal CloudWatch integration shall query only the regions configured on the connection. | T |
| REQ-INT-077 | A Resolve CloudWatch connection shall query only the log groups on its Log Group Allow List when the list is set. | R |

## Notes

- Question: Prefix entries in the allow list: the spec says "allow list" without syntax. Proposal: exact or trailing `*` only. **Default (applies unless the owner objects):** exact, or a trailing `*` only.
- Depends on M09-11 for the connection and role.
