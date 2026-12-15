---
id: M17-12
title: Kubernetes read-only binding
epic: M17
priority: P1
status: dropped
size: M
depends_on: [M02-03, M17-09]
reqs: []
---

## Goal

When Kubernetes is added (M09), read it only through a read-only ServiceAccount with get, list and watch verbs, through a connector that is required for every Kubernetes integration, with each integration bound to exactly one cluster context.

## Current state

- No Kubernetes integration exists (notes for REQ-DEP-021 and REQ-INT-038). The Helm chart and the gateway's Kubernetes client are not built.
- Nothing in the repo grants cluster access.

## Scope

- RBAC manifest `deploy/helm/` or `deploy/k8s/` (not `deploy/sim/`, which is locked): a ServiceAccount and a ClusterRole with verbs `get`, `list`, `watch` only, and no `create`, `update`, `patch`, `delete` or `exec` in any rule (the check is a test on the manifest).
- Declarative entry for a Kubernetes integration in `gateway/integrations.yaml` (M17-09) with a required `cluster` field (kubeconfig context name) and a `connector` reference. The schema refuses an entry with no connector or with two cluster values.
- Gateway client: refuses to create a Kubernetes client for a context not bound to the integration.
- Write verbs (restart, scale, undo) are M09 and go through the action executor, not this ticket.

## Acceptance criteria

- [ ] REQ-DEP-021: the ClusterRole grants only get, list and watch (test parses the manifest).
- [ ] REQ-DEP-021: a manifest adding any other verb fails the test.
- [ ] REQ-INT-038: a Kubernetes integration with no connector reference fails validation.
- [ ] REQ-INT-038: an integration with two cluster values fails validation; one value passes.
- [ ] REQ-INT-038: a client request for a context not bound to the integration is refused (unit test with a fake client factory).

## Tests

- New unit tests `tests/test_k8s_binding.py`: manifest verbs, schema cases, client binding. No cluster access; no network.
- `make test` and `make lint` green.
- Live check is M09's work.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.

- Blocked on M09 for an actual Kubernetes integration. This ticket builds the rules and their tests so M09 can plug in.
- Cross-epic: the Kubernetes read tools themselves are M09 (INT E4 and E6). The write verbs are M09 and M16.
- Soft link: M09-09 (the Kubernetes connector this binding serves); until then the rules and their tests ship alone.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-021 | The Satellite shall read the Kubernetes API in read-only mode using get, list and watch verbs only. | R |
| REQ-INT-038 | A Traversal Connector shall be required for any Kubernetes integration, and each Kubernetes integration shall be bound to one cluster. | T |
