---
id: M09-10
title: Kubernetes read-only verb and resource allowlist
epic: M09
priority: P1
status: todo
size: S
depends_on: [M09-09]
reqs: [REQ-DEP-213, REQ-GOV-038, REQ-INT-073]
---

## Goal

Make the Kubernetes connector refuse every request outside a fixed read-only verb and resource allowlist, and accept only typed
read tools or a command that parses into one allowed read operation.

## Current state

- Nothing runs `kubectl`. The agent's Bash is denied by rule (`agent/bin/cinipal-agent`, deny list lines 124 to 145), which
  is a rule in one place, not an allowlist in the gateway.
- M09-09 builds the connection and the reader role. This ticket adds the request-level limit.

## Scope

- Allowlist in the Kubernetes adapter (one module, data in a YAML file in the repo): verbs `get`, `list`, `watch`. Denied: `create`,
  `update`, `patch`, `delete`, `deletecollection`, `exec`, `portforward`, `attach`, `impersonate`, and any verb not in the list.
- Resource rules: `secrets` denied; subresources `pods/exec`, `pods/portforward`, `pods/attach` denied; wildcards in `apiGroups`,
  `resources`, `verbs` and `namespaces` refused (REQ-DEP-213, REQ-GOV-038).
- Read-only `kubectl` (REQ-INT-073): if a command tool exists, it parses argv without a shell. It accepts only the documented read
  verbs (`get`, `describe`, `logs` without `-f`, `top`, `version`, `api-resources`). It refuses any pipe, redirect, `;`, `&&`,
  `||`, backtick, `$(`, `--watch`, `-f` (streaming) and `--as` (impersonation).
- Typed read tools (preferred) use the same allowlist and need no command parsing.

## Acceptance criteria

- [ ] A request with verb `create`, `delete`, `patch`, `exec` or `portforward` is refused before any API call (REQ-GOV-038).
- [ ] A request for `secrets`, for `pods/exec` or for `pods/portforward` is refused (REQ-DEP-213).
- [ ] A wildcard in an API group, resource, verb or namespace is refused (REQ-DEP-213).
- [ ] A command string containing a pipe, redirect, `;`, `&&`, `$(`, `--watch`, `-f` or `--as` is refused and nothing runs (REQ-INT-073).
- [ ] A documented read command (for example `get pods -n payments`) is allowed and produces one read call.
- [ ] The allowlist file is the single source; a test fails when a verb is added to it without a review tag.

## Tests

- Unit (`tests/test_k8s_allowlist.py`, new file): table of allowed and refused requests and command strings; no subprocess is started (patched to fail).
- `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-213 | Traversal Kubernetes access shall not be granted secrets, `pods/exec`, port forwarding, write verbs, wildcards or impersonation. | R,T |
| REQ-GOV-038 | The Traversal Kubernetes integration shall use read-only access and shall not request secrets, `pods/exec`, port forwarding, write verbs, wildcards or impersonation. | T |
| REQ-INT-073 | Traversal Kubernetes investigations shall allow only the documented read-only kubectl operations and shall reject mutating, streaming, piped, redirected or chained commands. | T |

## Notes

- Question: Is `kubectl logs` a documented read operation? Proposal: yes, without `-f`, with a required `--tail` or `--since` limit. **Default (applies unless the owner objects):** yes, without `-f`, with a required `--tail` or `--since`.
- Question: Should there be a command tool at all, or only typed tools? Proposal: typed tools only in M09, and the kubectl parser deferred. Then REQ-INT-073 is met by refusing all non-typed commands. **Default (applies unless the owner objects):** typed tools only; refuse every non-typed command.
- Depends on M09-09 for the connection. REQ-GOV-038 is the same rule as REQ-DEP-213 in governance wording and is tested once.
