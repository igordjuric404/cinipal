---
id: M09-09
title: Kubernetes connection, RBAC and namespaces
epic: M09
priority: P1
status: done
size: M
depends_on: [M09-01, M02-03, M02-05, M09-15]
reqs: [REQ-DEP-081, REQ-INT-104, REQ-INT-246, REQ-INT-245, REQ-KNW-171, REQ-KNW-184, REQ-INT-085]
---

## Goal

Add a Kubernetes connector bound to one cluster, authenticated with short-lived ServiceAccount tokens, verified against the
cluster CA, with read-only RBAC as the authoritative limit and a namespace include list.

## Current state

- No Kubernetes integration. The agent has no cluster access; its shell is denied (`agent/bin/cinipal-agent`, deny list lines 124 to 145).
- The demo stack has no cluster. `docs/product/spec/01-integrations.md` describes the Traversal ServiceAccount TokenRequest flow (line 1891) and the ClusterRole (line 1954).

## Scope

- Connector plugin `kubernetes` (M02 interface), built on the official **`kubernetes`** Python client (`kubernetes.client`, D25 — do not hand-roll API server HTTP, auth, or pagination). `connection` block: `cluster` (name, one per connection), `api_server` (URL), `ca_secret_ref`
  (CA bundle in the M09-01 credential store), `service_account` (namespace and name), `namespace_include_list` (may be empty), `environment`.
- One cluster per connection (REQ-INT-104): a tool call with a different cluster is refused.
- TLS (REQ-DEP-081): the API server certificate is verified against the CA from the credential store. No insecure-skip-verify option.
- Auth (REQ-INT-246): ServiceAccount TokenRequest by default. The connector mints a short-lived token for the target ServiceAccount.
  A static bearer token is accepted only when the API server does not support TokenRequest, and the connection records why.
- RBAC (REQ-INT-245, REQ-KNW-171): ship the reader ClusterRole as a manifest in the repo with verbs `get`, `list`, `watch` only.
  A test reads the manifest and fails if any other verb appears. The cluster RBAC is the authoritative limit; the connector's
  own filters are a second layer.
- Namespaces: when `namespace_include_list` is empty, all namespaces are read (REQ-KNW-184). When set, every namespaced read is limited to
  the listed namespaces (REQ-INT-085).

## Acceptance criteria

- [ ] The API server certificate is checked against `ca_secret_ref`; a connection with a wrong CA fails health and no read is sent (REQ-DEP-081).
- [ ] A connection with TokenRequest support uses a minted short-lived token; a static token is used only when TokenRequest returns "unsupported" and the connection says so (REQ-INT-246).
- [ ] The reader ClusterRole manifest grants only `get`, `list` and `watch` (REQ-INT-245, REQ-KNW-171).
- [ ] A tool call for a cluster other than the connection's cluster is refused (REQ-INT-104).
- [ ] With an empty include list, reads cover all namespaces; with a list set, a read in an unlisted namespace is refused (REQ-KNW-184, REQ-INT-085).
- [ ] No secret, `pods/exec` or port-forward resource is requested by any connector call (checked with the M09-10 allowlist).

## Tests

- Unit (`tests/test_kubernetes_connector.py`, new file): CA validation with a fake API server certificate; TokenRequest mock and fallback;
  namespace include and empty-list behaviour; cluster mismatch.
- Manifest test (`tests/test_k8s_rbac_manifest.py`, new file): parse the reader ClusterRole YAML and assert verbs.
- No cluster in unit tests. Optional live check in `scripts/` against a local kind cluster, if one is available; the demo stack has none.
- `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-081 | A Kubernetes integration reached through a Connector shall validate the API server certificate with the upstream trust configuration. | T |
| REQ-INT-104 | A Traversal Kubernetes integration shall be bound to one cluster. | T |
| REQ-INT-246 | A Traversal Kubernetes connection shall use a ServiceAccount TokenRequest by default and a static bearer token only when TokenRequest is unsupported. | T |
| REQ-INT-245 | A Resolve Kubernetes Satellite ClusterRole shall grant only get, list and watch. | R,T |
| REQ-KNW-171 | Use Kubernetes RBAC as the authoritative boundary for what the Kubernetes integration may read. | T |
| REQ-KNW-184 | Watch all namespaces for Kubernetes when `namespaceIncludeList` is empty. | R |
| REQ-INT-085 | A Resolve Kubernetes connection shall limit reads to the namespaces in `namespaceIncludeList` when the list is set. | R |

## Notes

- Question: Which identity mints the TokenRequest token? It needs `create` on `serviceaccounts/token` for the target ServiceAccount only, and this is not the reader role. Confirm the minting identity. **Default (applies unless the owner objects):** a separate identity with `create` on `serviceaccounts/token` for the named target ServiceAccount only, never the reader role.
- Question: The epic `delivers` text includes "restart/scale/undo", which is write. This ticket is read only. See EPIC.md. **Default (applies unless the owner objects):** read-only; write verbs deferred.
- Question: Cluster-scoped reads (nodes, namespaces list): allowed under the include list or refused? Proposal: allowed, because RBAC limits them. **Default (applies unless the owner objects):** allowed; RBAC limits them.
- Cross-epic: the CloudFormation/EKS path (EKS Access Entry) is for M17 and M20 and is not built here.
- Team level excluded (no enterprise features).
