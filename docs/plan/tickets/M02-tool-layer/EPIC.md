---
id: M02
title: Tool layer and connector framework
phase: 1
priority: P0
status: todo
depends_on: [M01]
---

## Goal

Give Cinipal one place where every tool call goes: a connector plugin interface, an MCP tool server for the agent, an encrypted credential store, a per-connection permission model, and an evidence ledger. After this epic the agent reads data only through the tool server, and a write runs only after policy and approval checks pass.

## Why

Gap areas this epic closes (from the gap maps listed in the master epic input):

- INT E1, Platform core: connections, credential broker, tool permissions, limits (`docs/product/gaps/01-integrations-gaps.md`).
- DEP E2, Credential vault and injection (`docs/product/gaps/02-deployment-data-security-gaps.md`).
- UI E3, Tool registry, MCP client and integration health (`docs/product/gaps/06-interfaces-apis-gaps.md`).
- ENG E1 and GOV E10 items that concern tool-call guardrails (`docs/product/gaps/07-governance-identity-gaps.md`).

Today Cinipal has no connection model, no credential store and no tool registry. The agent reads Loki and Prometheus through two bash helpers (`agent/bin/cinipal-logs`, `agent/bin/cinipal-metrics`), and the only writes are six fixed fix calls in `connector/app/messages.py` `FIX_ACTIONS`.

Blueprint reference: `docs/product/gap-blueprint.md` section 3 (M2 row) and section 4 (rules 1, 2, 3, 5).

Note on the `R` and `T` tags in the requirement texts: they name the vendor in the spec (the reference products), not Cinipal. This epic adopts the requirements for Cinipal.

## Child tickets

| Id | Title | Priority | Size | Depends on | Reqs | Build order |
|---|---|---|---|---|---|---|
| M02-01 | Tool registry and permission model | P0 | M | [M01-01] | 4 | 1 |
| M02-02 | Encrypted secret store | P0 | M | [M01-01] | 3 | 2 |
| M02-03 | Connection model, save-verify-rollback and health status | P0 | M | [M02-01, M02-02, M01-01] | 4 | 3 |
| M02-04 | Credential injection and write-credential isolation | P0 | M | M02-02, M02-03 | 3 | 4 |
| M02-05 | Tool server boundary and evidence ledger | P0 | M | M01-01, M02-01, M02-04, M06-02, M17-07 | 1 | 5 |
| M02-06 | Execution gate: permission re-check at approval and before run | P0 | M | M02-01, M02-03, M02-05, M03-03, M03-05 | 4 | 6 |
| M02-07 | Query guardrails and redaction refusal | P1 | S | M02-05 | 2 | 7 |
| M02-08 | Permission resolution: task and org levels | P1 | M | M02-01, M02-06 | 2 | 8 |
| M02-09 | Connection scope text and approver check | P1 | M | M02-03, M02-06 | 2 | 9 |
| M02-10 | Health check and test query | P1 | S | M02-03, M02-05 | 2 | 10 |
| M02-11 | Investigation budgets and usage limits | P1 | M | [M01-01] | 2 | 11 |
| M02-12 | MCP client: connect, discovery and health | P1 | M | M02-01, M02-05 | 3 | 12 |
| M02-13 | MCP tool classification and approval default | P1 | S | M02-01, M02-12 | 3 | 13 |
| M02-14 | MCP timeouts and authentication methods | P1 | M | M02-04, M02-12 | 4 | 14 |
| M02-15 | Service-account API keys (`dropped`) | P1 | S | [M01-01] | 0 | 15 |

Total: 39 requirements (11 P0, 28 P1) in the 14 live child tickets, each in exactly one child ticket.

## Exit criteria

- [ ] Every child ticket M02-01 to M02-14 is done and its acceptance criteria pass (M02-15 dropped).
- [ ] Every connection and tool has a permission, a classification and an owner org (`org_id`).
- [ ] No integration credential is in the agent container, in a model prompt, or in a stored event (verified by test).
- [ ] A write tool that is not yet classified or approved cannot run, and an approval cannot run a different action.
- [ ] The existing happy path (`make e2e-demo`, locked `e2e/`) still passes. Fix calls go through the new gate.
- [ ] `python3 -I /tmp/cinipal-plan/check_epic.py M02` prints OK.

## Out of scope

- Admin UI pages (Integrations page, connection-health badge, scope table): M04 web app shell. This epic provides the API and data.
- Approval lifecycle (expiry, frozen args, statuses, approver rules, action history): M03.
- Outbound-only gateway, sidecar deployment and egress allowlist (the full version of DEP-089): M17.
- Usage metering, limits UI and analytics (the counters of M02-11 only): M12.
- Service-account OAuth, SAML/OIDC, teams and group mapping: M19.
- Provider connectors (Grafana, Datadog, Kubernetes, GitHub, ...): M09. This epic builds the interface and the demo connector only.
- Egress control and TLS: M17.
- Enterprise features (owner decision 2026-12-15): service-account API keys (M02-15), per-connection and per-user/group access lists, team overrides and team disable, and service-account approval rules. Not built.

## Risks and open questions

- Scope is XL in the blueprint. The 15 tickets are sized M or S, but the total is more than 6 weeks for one engineer. Two people can run M02-01 to M02-05 and M02-12 in parallel after M01.
- The locked e2e suite drives the fix path and the agent replay fixtures. Moving reads into the tool server changes how the agent gets data. Any change under `e2e/` or `agent/fixtures/` is out of bounds (CLAUDE.md). Keep the old helpers working until the owner agrees on a migration.
- Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): Does M02 own the investigation budgets (M02-11), or should they move to M12 metering? Ticket M02-11 is written as a dependency-free counter that M12 can take over.
- Waits on decision D22 ([DECISIONS.md](../../DECISIONS.md)): Should the demo `orders-sync` connection be seeded as write-enabled at start? Without that, the existing fix path breaks once M02-06 enforces write flags. See M02-06 notes.
