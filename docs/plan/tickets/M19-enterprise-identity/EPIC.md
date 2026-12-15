---
id: M19
title: Enterprise identity
phase: 4
priority: P1
status: dropped
depends_on: [M04]
---

## Goal

Add per-team permissions, per-team integration access and the team model they need. This folder covers only the P0/P1 slice of master epic M19 (its three P1 requirements, all in area epic E6, teams and group mapping). SSO (SAML and OIDC), SCIM, sign-in enforcement, group mapping from the identity provider, per-connection access and service accounts are later work and are not ticketed here.

## Why

Gap area: `docs/product/gaps/07-governance-identity-gaps.md` (E6 teams and group mapping). Blueprint: `docs/product/gap-blueprint.md` section 3 (M19 row, depends on M04, phase 4). The repo has no team model, and no integration enable flag exists (gap notes for REQ-GOV-012, 013 and 018).

## Child tickets

| Id | Title | Priority | Size | Depends on | Reqs | Build order |
|---|---|---|---|---|---|---|
| M19-01 | Team model and per-team tool overrides (`dropped`) | P1 | M | M01-01, M03-02, M04-02 | 0 | 1 |
| M19-02 | Per-team integration disable (`dropped`) | P1 | S | M02-03, M02-05, M19-01 | 0 | 2 |

Total: 2 child tickets, both dropped; 0 live requirements (3 removed as enterprise).

## Exit criteria

- [ ] Every REQ in the child tables above has its acceptance criteria met and its test passing in `make test`.
- [ ] A team override changes what its members' investigations, chats and tasks may call, and nothing else (M19-01).
- [ ] Disabling an integration for a team removes its tools from that team and from nobody else (M19-02).
- [ ] The locked e2e suite still passes; `e2e/`, `agent/fixtures/` and `deploy/sim/` are not edited.

## Out of scope

- SAML and OIDC SSO, SCIM provisioning, sign-in enforcement and group mapping from the identity provider (GOV E5, E6 beyond the team model).
- Per-connection access for people and service accounts (GOV E7).
- Enterprise features (owner decision 2026-12-15): this whole epic: the team model, per-team tool overrides and per-team integration disable (M19-01, M19-02; REQ-GOV-012, REQ-GOV-013, REQ-GOV-018).
- Team-scoped knowledge and skills (KNW E2).

## Risks and open questions

- Waits on decision D14 ([DECISIONS.md](../../DECISIONS.md)): "Tasks" in REQ-GOV-013 refers to scheduled and background tasks. M15-05 builds schedules; confirm that the team scope applies to those rows and not only to a future task model.
- Waits on decision D14 ([DECISIONS.md](../../DECISIONS.md)): when a person is in two teams with different overrides for one tool, which wins? The spec is silent. Default in this ticket: the most restrictive wins.
- Cross-epic: REQ-GOV-018 depends on the connection model. M02 defines connections; M09 adds the real integrations. The team model in M19-01 is the prerequisite for both tickets.
