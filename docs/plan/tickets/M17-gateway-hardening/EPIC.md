---
id: M17
title: Deployment hardening
phase: 3
priority: P0
status: todo
depends_on: [M02]
---

## Goal

Harden how Cinipal runs in a customer's environment: encryption at rest and in transit, a gateway that makes outbound calls only to allowed destinations and records them without secrets, non-root containers with dropped capabilities, per-worker identity and sandboxing, and a clean stop. This folder covers only the P0/P1 slice of master epic M17 (23 requirements: 3 P0, 20 P1). Later P2/P3 items of M17, including the Helm chart, are not ticketed here.

## Why

Gap areas: `docs/product/gaps/02-deployment-data-security-gaps.md` (E5 encryption and TLS, E9 gateway and packaging, E12 sandbox), `docs/product/gaps/01-integrations-gaps.md` (E10 connector, gateway and satellite operations). Blueprint: `docs/product/gap-blueprint.md` section 3 (M17 row) and section 4 (rules 1 and 2: the agent has no credentials, every call passes one place). The current repo has no encryption at rest, no TLS between services, root containers in `connector/`, `demo/` and `standin/`, and no egress control.

## Child tickets

| Id | Title | Priority | Size | Depends on | Reqs | Build order |
|---|---|---|---|---|---|---|
| M17-01 | AES-256 encryption at rest | P0 | M | M01-01, M02-02 | 1 | 1 |
| M17-02 | TLS at the edge (1.2 or later) | P0 | M | M04-01 | 1 | 2 |
| M17-03 | Per-worker identity, isolated credentials, read-only by default | P0 | M | M01-01, M02-04, M02-05, M03-03 | 2 | 3 |
| M17-04 | Container hardening: non-root, no escalation, dropped capabilities | P1 | M | none | 1 | 4 |
| M17-05 | Gateway runtime: health | P1 | M | M02-05 | 1 | 5 |
| M17-06 | Internal TLS between services (single-tenant) (`dropped`) | P1 | M | M17-02 | 0 | 6 |
| M17-07 | Gateway egress allowlist | P1 | M | none | 1 | 7 |
| M17-08 | Gateway HTTP audit records, secret-free | P1 | M | M06-01, M06-02, M17-07 | 2 | 8 |
| M17-09 | Declarative integrations file (`dropped`) | P1 | S | M02-03 | 0 | 9 |
| M17-10 | Sandbox stop and resume | P1 | M | M01-02 | 2 | 10 |
| M17-11 | Prompt-injection defenses | P1 | M | M02-01 | 1 | 11 |
| M17-12 | Kubernetes read-only binding (`dropped`) | P1 | M | M02-03, M17-09 | 0 | 12 |

Total: 9 live child tickets (M17-06, M17-09 and M17-12 dropped), 12 requirements, each in exactly one live child.

## Exit criteria

- [ ] Every REQ in the child tables above has its acceptance criteria met and its test passing in `make test`.
- [ ] All three P0 items (REQ-DEP-160, REQ-DEP-161, REQ-DEP-201) are met and verified on a clean install.
- [ ] No container in the repo runs as root except where a ticket records an accepted exception.
- [ ] Every outbound HTTP call from the gateway passes the allowlist and writes an audit record with no secret (M17-07, M17-08).
- [ ] A stop request cancels an in-flight turn and reports the end reason (M17-10).
- [ ] The locked e2e suite still passes after each ticket; `e2e/`, `agent/fixtures/` and `deploy/sim/` are not edited.

## Out of scope

- Helm chart and packaging (DEP E9 beyond REQ-DEP-020 and REQ-DEP-041).
- Kubernetes read integration itself (M09). M17-12 only sets the RBAC and binding rules.
- Enterprise features (owner decision 2026-12-15): the in-network gateway (Satellite, Connector, Processor, Edge Controller) and its hardening, single-tenant and BYOC profiles, internal TLS between services (M17-06), the declarative integrations file (M17-09) and Kubernetes read binding through the gateway (M17-12). Cinipal's own TLS, sandbox and egress allowlist stay in scope.
- Stop controls in the web UI (M04) and multi-step plan cancellation (M16).

## Risks and open questions

- Waits on decision D7 ([DECISIONS.md](../../DECISIONS.md)): the spec's "Satellite" and "Connector" are the blueprint's gateway. In this repo, `connector/` is the Slack connector. Decide whether the gateway is a new service or the connector split in two. Most tickets assume a new `gateway/` service that the connector calls.
- Waits on decision D7 ([DECISIONS.md](../../DECISIONS.md)): the connector must use the Docker socket to start per-turn containers, which is root-equivalent. M17-04 cannot make it UID 1000 without a runner change. Decide whether a separate runner service with the socket is acceptable.
- Cross-epic: M17-12 depends on M09 (Kubernetes integration). Until M09 lands, it is a design and test-only ticket.
- Cross-epic: REQ-DEP-201 and REQ-DEP-217 touch RBAC from M04 and policy from M03; those tickets must land first for full acceptance.
