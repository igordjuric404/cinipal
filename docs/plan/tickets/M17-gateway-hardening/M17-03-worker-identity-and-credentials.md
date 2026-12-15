---
id: M17-03
title: Per-worker identity, isolated credentials, read-only by default
epic: M17
priority: P0
status: todo
size: M
depends_on: [M01-01, M02-04, M02-05, M03-03]
reqs: [REQ-DEP-201, REQ-DEP-217]
---

## Goal

Give every agent run (each Worker turn) its own identity with least-privilege, read-only access by default, and isolated credentials, so no run ever holds the credentials of another run or of a connection it does not need.

## Current state

- Each turn runs in a fresh container with `docker run` from `connector/app/agent.py` (`docker_command`). The container gets the model token and the read-only KB volume. Its tools are read-only (`agent/bin/cinipal-agent` deny rules, `--permission-mode dontAsk`).
- There is one shared agent image and one identity. No per-agent identity, no RBAC and no per-worker credentials exist (notes for REQ-DEP-201 and REQ-DEP-217).
- Credentials for connectors do not exist yet (M02 credential store).

## Scope

- Table `agent_identities` (M01): `id`, `org_id`, `worker_id`, `turn_kind`, `role` (read_only by default), `connection_ids` (allowlist), `created_at`, `revoked_at`.
- Each turn gets a short-lived token minted by the connector for its identity. The tool server (M02) checks the token on every call and applies the identity's allowlist before the policy engine (M03) runs.
- Per-connection secrets are never in the container env; the tool server fetches them from the credential store and returns only tool results (blueprint rule 1).
- Read-only default: `role=read_only` is the only value accepted unless an admin grants `write` through a policy (M03). Write actions run in the action executor, not in the turn (blueprint rule 3).
- RBAC: identity grants are checked against the M04 role of the human who started the Worker (Admin, Member, Read-only).
- Revocation: `revoked_at` set on Worker delete or stop; the tool server rejects the token.

## Acceptance criteria

- [ ] REQ-DEP-201: a turn container's environment contains no connector credential (test on `docker_command` output).
- [ ] REQ-DEP-201: a tool call with a token for identity A to a connection not in A's allowlist is refused (unit test on the tool server check).
- [ ] REQ-DEP-217: each turn has its own identity row; two turns of one Worker have distinct tokens.
- [ ] REQ-DEP-217: a new identity defaults to `read_only`; a write grant without a policy entry is refused.
- [ ] A revoked identity's token is refused on the next call.
- [ ] Each identity row carries `org_id`.

## Tests

- New unit tests `tests/test_identity.py`: allowlist check, read-only default, token expiry and revocation, distinct tokens per turn. No network.
- Unit test `tests/test_agent_env.py`: the launch env list for the agent has no credential names.
- No e2e change; the locked happy path must still pass once the owner runs it.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-201 | Every Traversal Worker shall run sandboxed with isolated credentials and role-based access controls. | T |
| REQ-DEP-217 | Each Traversal agent shall use a distinct identity with least-privilege, read-only access by default. | T |

## Notes

- Depends on M02-04 and M02-05 (credential isolation and tool server), M03-03 (policy check) and M01-01 (agent_identities table). Roles come from M04-02 as a soft link.
- Waits on decision D2 ([DECISIONS.md](../../DECISIONS.md)): the model token stays in the container (blueprint rule 1 forbids credentials in the agent except the model API). Confirm this is the accepted exception.
- Sandbox isolation of the filesystem and resume is M17-10, not this ticket.
- Soft link: M04-02 (roles for the grant check); until then the role check is the stub described above, which returns Member.
