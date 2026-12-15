---
id: M15
title: Workers, tasks, issues
phase: 3
priority: P1
status: todo
depends_on: [M08, M10]
---

## Goal

Give incident channels a Worker that behaves like a persistent, accountable teammate: it posts only what the channel wants, keeps one cited scratchpad per incident, runs user-owned schedules, and only takes follow-ups from the right person. This folder covers only the P0/P1 slice of master epic M15 (all nine of its P1 requirements). The rest of M15 (Issues that group alerts by root cause, event-driven tasks, persistent Worker roles, and the P2/P3 items) is later work and is not ticketed here.

## Why

Gap areas: `docs/product/gaps/04-workflows-gaps.md` (E7 incident co-pilot, E8 scheduled work, E9 issues), `docs/product/gaps/03-investigation-engine-gaps.md` (session ownership, provider data terms), `docs/product/gaps/07-governance-identity-gaps.md` (admin-only triggers, which need the roles model). Blueprint: `docs/product/gap-blueprint.md` section 2, items 5 and 6 (one alert source, flat investigation) and the "Top gap 3" durable scheduler referenced in the workflow gap map.

## Child tickets

| Id | Title | Priority | Size | Depends on | Reqs | Build order |
|---|---|---|---|---|---|---|
| M15-01 | Model provider data terms (ZDR and no training) (`dropped`) | P1 | S | none | 0 | 1 |
| M15-02 | Session owner and admin checks | P1 | M | none | 2 | 2 |
| M15-03 | Incident posting controls: proactive switch, pinned summary, mentions always answered | P1 | M | none | 3 | 3 |
| M15-04 | Incident scratchpad with citations | P1 | M | M01-01, M02-05 | 1 | 4 |
| M15-05 | Worker schedules: store, durable scheduler, Slack create/list/edit/delete | P1 | M | M01-01, M01-02, M15-04 | 1 | 5 |

Total: 4 live child tickets (M15-01 dropped), 7 requirements, all in exactly one live child each.

## Exit criteria

- [ ] Every REQ in the child tables above has its acceptance criteria met and its test passing in `make test`.
- [ ] A non-owner cannot send an API or MCP follow-up on another person's session (M15-02).
- [ ] With proactive posting off, an incident channel shows one agent summary message plus mention replies only (M15-03).
- [ ] Each incident has a scratchpad row whose every conclusion, mitigation and risk item cites evidence (M15-04).
- [ ] A user-created schedule fires once after a connector restart, with no duplicate run (M15-05).
- [ ] The locked e2e suite still passes (`e2e/` and `agent/fixtures/` are not edited).

## Out of scope

- Issues grouping alerts by root cause and tracking the fix (WF E9): not in this slice.
- Event-driven tasks and the schedules web view (WF E8 beyond WF-059).
- Persistent Worker roles per role and their web management (the minimal `workers` row in M15-04 is all this slice needs).
- Quiet-channel auto-pause, Stop proactive mode, mute-for-everyone and similar controls in the spec's A2.4 (not P0/P1 requirements in this slice).
- Schedule expiry rules and usage-based schedule refusal (spec A2.5), which are not in WF-059.
- Enterprise features (owner decision 2026-12-15): model provider data terms and zero-data-retention (M15-01, REQ-ENG-161, REQ-ENG-162).

## Risks and open questions

- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): REQ-ENG-139 (owner must send follow-ups) is read here as applying to API and MCP follow-ups and to personal chats (REQ-ENG-140). It must not gate Slack mentions in incident channels, because REQ-WF-046 requires every mention to be answered. Confirm this reading before M15-02 is built.
- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): who is the "owner" of an alert-started investigation that no person started? Proposed: the alert source, which means only admins can follow up. Needs a decision.
- Question: REQ-ENG-023 covers trigger registration, but triggers do not exist in the repo yet (M05 creates alert triggers). Is the admin check built now as a function, or after M05? **Default (applies unless the owner objects):** write the function now; wire it to triggers after M05.
- Cross-epic: REQ-ENG-023 belongs to area epic E12 (governance) and needs the M04 roles model. It is kept here because the master-epic file assigns it to M15.
- Cross-epic: the pinned living summary (REQ-WF-048) is also in M11 Slack v2 scope. M11 owns the generic pin API; M15-03 owns the incident-specific pin.
